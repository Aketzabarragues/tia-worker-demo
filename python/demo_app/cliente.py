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
import time
from collections.abc import Callable, Sequence
from typing import Any

from demo_app import protocolo as p

_EOF = object()  # centinela: el reader thread encontró fin de stdin del worker

# nucleo/tia/servicio.py:60 AVISO_TIA_CERRADO (literal de la app).
AVISO_TIA_CERRADO = "TIA Portal se ha cerrado o no responde"
# Reintentos de 'conectar' cuando el propio conectar falla por timeout/muerte:
# el pid solo viene de la peticion (todavia no hay pid recordado).
_REINTENTOS_CONECTAR = 2
_PAUSA_REINTENTO = 0.5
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
        # Excepcion: 'cancelar' salta este bloqueo (ver cancelar()).
        self._lock_envio = threading.Lock()
        # Serializa solo la escritura stdin (peticion en curso y 'cancelar').
        self._lock_escritura = threading.Lock()
        self._callback_progreso: Callable[[dict[str, Any]], None] | None = None
        self._proc: subprocess.Popen[str] | None = None
        # Despacho por id: cada peticion espera en su propia cola, para que
        # 'cancelar' (en paralelo) no robe la respuesta ni los eventos de
        # la peticion en curso. _cola_mala: lineas sin id o no-JSON.
        self._despacho: dict[int, queue.Queue[Any]] = {}
        self._lock_despacho = threading.Lock()
        self._cola_mala: queue.Queue[Any] = queue.Queue()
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
        # El reader thread viejo se reconoce por el proc que lee y no
        # despacha en el worker relanzado (ver _bucle_lectura).
        with self._lock_despacho:
            self._despacho.clear()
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
            target=self._bucle_lectura, args=(self._proc,), daemon=True
        )
        lector.start()

    def _bucle_lectura(self, proc: subprocess.Popen[str]) -> None:
        """Lee stdout hasta EOF y despacha cada linea por su 'id'."""
        assert proc.stdout is not None
        while True:
            linea = proc.stdout.readline()
            if linea == "":
                if self._proc is proc:
                    with self._lock_despacho:
                        colas = list(self._despacho.values())
                    for cola in colas:
                        cola.put(_EOF)
                return
            if self._proc is not proc:
                return
            try:
                crudo = json.loads(linea)
            except json.JSONDecodeError:
                self._cola_mala.put(linea)
                continue
            if isinstance(crudo, dict) and isinstance(crudo.get("id"), int) \
                    and not isinstance(crudo.get("id"), bool):
                with self._lock_despacho:
                    cola = self._despacho.get(crudo["id"])
                if cola is not None:
                    cola.put(linea)
                else:
                    self._cola_mala.put(linea)
            else:
                self._cola_mala.put(linea)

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
        if op == p.CANCELAR:
            # 'cancelar' salta el bloqueo de ocupado: debe poder enviarse
            # mientras otra operacion esta en curso (el worker lo atiende
            # en su hilo lector, sin tocar Openness).
            return self.cancelar(timeout=timeout)
        if not self._lock_envio.acquire(blocking=False):
            return p.respuesta_error(
                None, p.OCUPADO, "Hay un trabajo en curso: Espera a que termine."
            )
        try:
            return self._enviar_con_reconexion(op, args, timeout)
        finally:
            self._lock_envio.release()

    def cancelar(self, timeout: float | None = None) -> p.Respuesta:
        """Envia 'cancelar' sin pasar por el bloqueo de ocupado.

        Solo escribe stdin (bajo _lock_escritura) y espera su propia
        respuesta por id; no toca _lock ni _lock_envio, asi que no
        bloquea ni es bloqueado por la operacion en curso.
        """
        if self._proc is None or self._proc.poll() is not None:
            return p.respuesta_error(None, p.WORKER_MUERTO,
                                     "el worker no esta en marcha para cancelar")
        self._siguiente_id += 1
        id_ = self._siguiente_id
        linea = p.serializar_peticion(p.Peticion(id=id_, op=p.CANCELAR, args={}))
        try:
            with self._lock_escritura:
                assert self._proc.stdin is not None
                self._proc.stdin.write(linea + "\n")
                self._proc.stdin.flush()
        except (BrokenPipeError, OSError):
            return p.respuesta_error(id_, p.WORKER_MUERTO,
                                     "el worker murio antes de aceptar 'cancelar'")
        espera = float(timeout) if timeout is not None else self._espera_para(p.CANCELAR)
        return self._esperar_respuesta(id_, espera)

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
                and op == p.CONECTAR
            ):
                pid_peticion = (args or {}).get("pid")
                if isinstance(pid_peticion, int) and not isinstance(pid_peticion, bool):
                    respuesta = self._reintentar_conectar(pid_peticion, respuesta)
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

    def _reintentar_conectar(self, pid: int, original: p.Respuesta) -> p.Respuesta:
        """Reintenta 'conectar' al pid de la peticion fallida.

        El propio 'conectar' fallo por timeout/muerte, asi que no hay pid
        recordado: se usa el pid que paso el llamador. Con exito guarda el
        pid y devuelve la respuesta del reintento; si todos fallan, devuelve
        el error original con el detalle del ultimo reintento anadido.
        """
        ultimo: p.Respuesta | None = None
        for intento in range(_REINTENTOS_CONECTAR):
            if intento:
                time.sleep(_PAUSA_REINTENTO)
            reconexion = self._reconectar(pid)
            if reconexion.ok:
                pid_nuevo = (reconexion.data or {}).get("pid")
                self._pid_conectado = (
                    pid_nuevo if isinstance(pid_nuevo, int)
                    and not isinstance(pid_nuevo, bool) else pid
                )
                return reconexion
            ultimo = reconexion
        detalle = ultimo.error if ultimo is not None else None
        assert original.error is not None
        return p.respuesta_error(
            original.id,
            original.error.tipo,
            original.error.mensaje
            + f"; reconexión al pid {pid} falló: "
            + (f"{detalle.tipo}: {detalle.mensaje}" if detalle else "sin detalle"),
        )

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
        linea = p.serializar_peticion(p.Peticion(id=id_, op=op, args=dict(args or {})))
        assert self._proc is not None
        try:
            with self._lock_escritura:
                assert self._proc.stdin is not None
                self._proc.stdin.write(linea + "\n")
                self._proc.stdin.flush()
        except (BrokenPipeError, OSError):
            self._matar()
            return p.respuesta_error(
                id_, p.WORKER_MUERTO, f"el worker murió antes de aceptar {op!r}"
            )
        espera = float(timeout) if timeout is not None else self._espera_para(op)
        respuesta = self._esperar_respuesta(id_, espera, op)
        if respuesta.error is not None and respuesta.error.tipo in (p.TIMEOUT, p.WORKER_MUERTO):
            self._matar()
            self._arrancar()
        return respuesta

    def _esperar_respuesta(self, id_: int, espera: float,
                           op: str = "cancelar") -> p.Respuesta:
        """Espera la respuesta de 'id_' en su cola del despacho.

        Los eventos de progreso se entregan al callback y no cortan la
        espera. Timeout/muerte se devuelven tipados (el llamador decide
        si relanza: _enviar_una_vez si, cancelar no).
        """
        import time

        cola: queue.Queue[Any] = queue.Queue()
        with self._lock_despacho:
            self._despacho[id_] = cola
        try:
            limite = time.monotonic() + espera
            while True:
                restante = limite - time.monotonic()
                if restante <= 0:
                    detalle = (f"timeout de {espera:g}s en {op!r}"
                               if op == "cancelar"
                               else f"timeout de {espera:g}s en {op!r}; worker reiniciado")
                    return p.respuesta_error(id_, p.TIMEOUT, detalle)
                try:
                    elemento = cola.get(timeout=min(0.05, restante))
                except queue.Empty:
                    try:
                        elemento = self._cola_mala.get_nowait()
                    except queue.Empty:
                        continue
                if elemento is _EOF:
                    return p.respuesta_error(
                        id_, p.WORKER_MUERTO, f"el worker murió procesando {op!r}")
                try:
                    crudo = json.loads(elemento)
                except json.JSONDecodeError as exc:
                    return p.respuesta_error(
                        id_, p.RESPUESTA_INVALIDA, f"JSON mal formado: {exc}")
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
                    id_, p.RESPUESTA_INVALIDA,
                    f"id {respuesta.id!r} inesperado (se esperaba {id_})")
            return respuesta
        finally:
            with self._lock_despacho:
                self._despacho.pop(id_, None)
