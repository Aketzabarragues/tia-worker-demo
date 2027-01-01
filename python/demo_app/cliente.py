"""Cliente del worker: lanza el proceso y serializa las llamadas.

Una petición a la vez (lock), tiempo máximo por operación (global o por
operación), reinicio del worker ante timeout o muerte, y cierre limpio.
"""

from __future__ import annotations

import contextlib
import json
import logging
import queue
import subprocess
import threading
from collections.abc import Callable, Sequence
from typing import Any

from demo_app import protocolo as p

_EOF = object()  # centinela: el reader thread encontró fin de stdin del worker

# nucleo/tia/servicio.py:60 AVISO_TIA_CERRADO (literal de la app).
AVISO_TIA_CERRADO = "TIA Portal se ha cerrado o no responde"
_log = logging.getLogger(__name__)


class ErrorCliente(Exception):
    """Base de los errores del cliente."""


class Cliente:
    """Habla con un worker (real o falso) por stdin/stdout con líneas JSON."""

    def __init__(
        self,
        comando: Sequence[str],
        *,
        timeout_default: float = 30.0,
        timeouts_por_op: dict[str, float] | None = None,
        stderr: Any = None,
        cwd: str | None = None,
    ) -> None:
        self._comando = [str(c) for c in comando]
        self._timeout_default = float(timeout_default)
        self._timeouts_por_op = {k: float(v) for k, v in (timeouts_por_op or {}).items()}
        self._stderr = stderr  # None = hereda el stderr del proceso padre
        self._cwd = cwd
        self._lock = threading.RLock()
        # Ocupado: una sola peticion en curso; la segunda (otro hilo) recibe
        # error tipado 'ocupado' en vez de esperar (nucleo/tia/servicio.py:407).
        self._lock_envio = threading.Lock()
        self._callback_progreso: Callable[[dict[str, Any]], None] | None = None
        self._proc: subprocess.Popen[str] | None = None
        self._cola: queue.Queue[Any] = queue.Queue()
        self._siguiente_id = 0
        # Ultimo pid de un 'conectar' con exito: tras relanzar el worker
        # por timeout o muerte se reconecta automaticamente a el.
        self._pid_conectado: int | None = None

    # --- acceso de prueba ---

    @property
    def proceso(self) -> subprocess.Popen[str] | None:
        """Último proceso lanzado (o None si nunca se arrancó)."""
        return self._proc

    @property
    def pid_conectado(self) -> int | None:
        """Pid del último 'conectar' con éxito (o None si no hubo)."""
        return self._pid_conectado

    # --- ciclo de vida ---

    def iniciar(self) -> None:
        with self._lock:
            if self._proc is None or self._proc.poll() is not None:
                self._arrancar()

    def reiniciar(self) -> None:
        """Mata el worker actual (si hay) y lanza uno nuevo."""
        with self._lock:
            self._matar()
            self._arrancar()

    def cerrar(self) -> None:
        """Cierra stdin, espera al worker y lo mata si no responde."""
        with self._lock:
            proc = self._proc
            if proc is None:
                return
            try:
                if proc.stdin is not None:
                    proc.stdin.close()
            except OSError:
                pass
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)

    def __enter__(self) -> Cliente:
        self.iniciar()
        return self

    def __exit__(self, *_exc: object) -> None:
        self.cerrar()

    # --- interna ---

    def _arrancar(self) -> None:
        # Cada arranche tiene su propia cola: el reader thread viejo solo
        # puede escribir en la suya (nunca en la del worker relanzado).
        cola: queue.Queue[Any] = queue.Queue()
        self._cola = cola
        self._proc = subprocess.Popen(
            self._comando,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._stderr,
            text=True,
            encoding="utf-8",
            bufsize=1,
            cwd=self._cwd,
        )
        lector = threading.Thread(
            target=self._bucle_lectura, args=(self._proc, cola), daemon=True
        )
        lector.start()

    def _bucle_lectura(self, proc: subprocess.Popen[str], cola: queue.Queue[Any]) -> None:
        """Lee líneas del stdout del worker hasta EOF; avisa por su cola."""
        assert proc.stdout is not None
        while True:
            linea = proc.stdout.readline()
            if linea == "":
                cola.put(_EOF)
                return
            cola.put(linea)

    def _matar(self) -> None:
        proc = self._proc
        if proc is None:
            return
        if proc.poll() is None:
            proc.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=5)
        self._proc = None

    def _espera_para(self, op: str) -> float:
        return self._timeouts_por_op.get(op, self._timeout_default)

    # --- API pública ---

    def poner_callback_progreso(
        self, callback: Callable[[dict[str, Any]], None] | None
    ) -> None:
        """Callback para eventos {"evento": "progreso", ...} del worker."""
        self._callback_progreso = callback

    def ocupado(self) -> bool:
        return self._lock_envio.locked()

    def enviar(
        self, op: str, args: dict[str, Any] | None = None, timeout: float | None = None
    ) -> p.Respuesta:
        """Envía una petición y devuelve la Respuesta del worker.

        Timeout o muerte del worker devuelven Respuesta de error tipada
        (tipo ``timeout`` / ``worker_muerto``) y relanzan el worker. Si
        antes hubo un ``conectar`` con éxito, tras relanzar se reconecta
        automáticamente a ese pid antes de devolver el error, para que la
        siguiente operación vuelva a tener portal. Si la reconexión
        falla, el error original se devuelve igual (con el motivo del
        fallo de reconexión añadido al mensaje).
        """
        if not self._lock_envio.acquire(blocking=False):
            return p.respuesta_error(
                None, p.OCUPADO, "Hay un trabajo en curso: Espera a que termine."
            )
        try:
            return self._enviar_con_reconexion(op, args, timeout)
        finally:
            self._lock_envio.release()

    def _enviar_con_reconexion(
        self, op: str, args: dict[str, Any] | None = None, timeout: float | None = None
    ) -> p.Respuesta:
        with self._lock:
            respuesta = self._enviar_una_vez(op, args, timeout)
            if respuesta.ok and op == p.CONECTAR:
                pid = (respuesta.data or {}).get("pid")
                if isinstance(pid, int) and not isinstance(pid, bool):
                    self._pid_conectado = pid
            if (
                respuesta.error is not None
                and respuesta.error.tipo in (p.TIMEOUT, p.WORKER_MUERTO)
                and op != p.CONECTAR
                and self._pid_conectado is not None
            ):
                reconexion = self._reconectar(self._pid_conectado)
                if not reconexion.ok:
                    detalle = reconexion.error
                    respuesta = p.respuesta_error(
                        respuesta.id,
                        respuesta.error.tipo,
                        respuesta.error.mensaje
                        + f"; reconexión al pid {self._pid_conectado} falló: "
                        + (f"{detalle.tipo}: {detalle.mensaje}" if detalle else "sin detalle"),
                    )
            if respuesta.error is not None and respuesta.error.tipo in (
                p.TIMEOUT,
                p.WORKER_MUERTO,
            ):
                _log.warning("%s (pid recordado: %s)", AVISO_TIA_CERRADO, self._pid_conectado)
            return respuesta

    def _reconectar(self, pid: int) -> p.Respuesta:
        """Reenvía ``conectar`` al pid recordado en el worker relanzado.

        Usa _enviar_una_vez (sin reconexión recursiva). Con el lock ya
        tomado por ``enviar`` (RLock). Si el worker quedó sin arrancar
        (pipe roto en _enviar_una_vez), se arranca antes de conectar.
        """
        if self._proc is None or self._proc.poll() is not None:
            self._arrancar()
        return self._enviar_una_vez(p.CONECTAR, {"pid": pid}, None)

    def _enviar_una_vez(
        self, op: str, args: dict[str, Any] | None = None, timeout: float | None = None
    ) -> p.Respuesta:
        """Una petición sin reconexión: timeout/muerte relanzan el worker."""
        if self._proc is None or self._proc.poll() is not None:
            self._arrancar()
        self._siguiente_id += 1
        id_ = self._siguiente_id
        peticion = p.Peticion(id=id_, op=op, args=dict(args or {}))
        linea = p.serializar_peticion(peticion)
        assert self._proc is not None
        try:
            assert self._proc.stdin is not None
            self._proc.stdin.write(linea + "\n")
            self._proc.stdin.flush()
        except (BrokenPipeError, OSError):
            self._matar()
            return p.respuesta_error(
                id_, p.WORKER_MUERTO, f"el worker murió antes de aceptar {op!r}"
            )

        espera = float(timeout) if timeout is not None else self._espera_para(op)
        while True:
            try:
                elemento = self._cola.get(timeout=espera)
            except queue.Empty:
                self._matar()
                self._arrancar()
                return p.respuesta_error(
                    id_, p.TIMEOUT, f"timeout de {espera:g}s en {op!r}; worker reiniciado"
                )
            if elemento is _EOF:
                self._matar()
                self._arrancar()
                return p.respuesta_error(
                    id_, p.WORKER_MUERTO, f"el worker murió procesando {op!r}"
                )
            try:
                crudo = json.loads(elemento)
            except json.JSONDecodeError as exc:
                return p.respuesta_error(id_, p.RESPUESTA_INVALIDA, f"JSON mal formado: {exc}")
            if p.es_evento_progreso(crudo):
                if self._callback_progreso is not None:
                    self._callback_progreso(crudo)
                continue
            break
        try:
            respuesta = p.parsear_respuesta(elemento)
        except p.ErrorProtocolo as exc:
            return p.respuesta_error(id_, p.RESPUESTA_INVALIDA, str(exc))
        if respuesta.id != id_:
            return p.respuesta_error(
                id_,
                p.RESPUESTA_INVALIDA,
                f"id {respuesta.id!r} inesperado (se esperaba {id_})",
            )
        return respuesta
