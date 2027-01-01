# Reescritura de historial (PREPARADA, NO EJECUTADA)

## Que se eliminaria del historial

El commit `a54b2cf` ("build(artefactos): publica los binarios generados en
Linux con sus notas") introdujo en el arbol git:

- `artefactos/linux-64/Siemens.Collaboration.Net.dll`
- `artefactos/linux-64/Siemens.Collaboration.Net.CoreExtensions.dll`
- `artefactos/linux-64/Siemens.Collaboration.Net.Logging.dll`
- `artefactos/linux-64/Siemens.Collaboration.Net.OperatingSystem.Windows.dll`
- `artefactos/linux-64/Siemens.Collaboration.Net.TiaPortal.Openness.Resolver.dll`
- `artefactos/linux-64/Siemens.Collaboration.Net.Windows.Authentication.dll`
- `artefactos/linux-64/demo`, `artefactos/linux-64/fake_worker` (PyInstaller Linux)
- `artefactos/linux-64/Newtonsoft.Json.dll` y varios `System.*.dll`

Motivo: la licencia de Siemens (Royalty-Free, `worker/ref/nuget/LICENSE_NuGet.org.md`
§3.1) concede un derecho "non-sublicensable and non-transferable" y §1.1 prohibe
"distribute the Software"; ademas NOTICE.md afirmaba que NO se copiaban al
repo. El estado ACTUAL del repo ya es correcto (`2c92c3d`, `6605b1c`): esas
rutas ya no estan en el indice y estan en `.gitignore`.

Solo queda el HISTORIAL con los objetos en los objetos del repo.

## Comando preparado (NO ejecutar sin orden explicita)

Requiere `git-filter-repo` (no incluido en git de forma nativa):

```powershell
pip install git-filter-repo
cd C:\ZC_Proyectos\Github\tia-worker-demo

# 1) Copia de seguridad ANTES de reescribir (imprescindible)
git clone --mirror . C:\Users\ZEUS\AppData\Local\Temp\opencode\tia-worker-demo-backup.git

# 2) Reescritura: quita las rutas de artefactos generados de TODOS los commits
git filter-repo --path artefactos/linux-64/demo `
                --path artefactos/linux-64/fake_worker `
                --path artefactos/linux-64/Newtonsoft.Json.dll `
                --path artefactos/linux-64/Siemens.Collaboration.Net.dll `
                --path artefactos/linux-64/Siemens.Collaboration.Net.CoreExtensions.dll `
                --path artefactos/linux-64/Siemens.Collaboration.Net.Logging.dll `
                --path artefactos/linux-64/Siemens.Collaboration.Net.OperatingSystem.Windows.dll `
                --path artefactos/linux-64/Siemens.Collaboration.Net.TiaPortal.Openness.Resolver.dll `
                --path artefactos/linux-64/Siemens.Collaboration.Net.Windows.Authentication.dll `
                --path artefactos/linux-64/System.CodeDom.dll `
                --path artefactos/linux-64/System.IO.FileSystem.AccessControl.dll `
                --path artefactos/linux-64/System.Security.AccessControl.dll `
                --path artefactos/linux-64/System.Security.Principal.Windows.dll `
                --path artefactos/linux-64/TiaWorker.exe `
                --path artefactos/linux-64/TiaWorker.exe.config `
                --invert-paths

# 3) Publicar (SOLO con orden explicita del usuario; el push es irreversible para los demás)
git push --force-with-lease origin main
```

Nota: `artefactos/linux-64/NOTAS.md` se conserva (hay que reescribir el
fichero si el filtro se lo come; comprobar con `git show --stat` tras el
`filter-repo`).

## Riesgos

1. **Force-push**: todos los clones y forks quedan desincronizados. Quien
   tenga el repo debe volver a hacer `git clone` o `git fetch + reset --hard`
   (sobre el nuevo `main`).
2. **Refs de PR**: las pull requests abiertas se re-aplican sobre el
   historico reescrito; GitHub las puede marcar como "conflicto" o cerrar.
   Los comentarios y revisiones quedan huerfanos.
3. **Caches**: GitHub conserva los blobs en caches de sus Servidores durante
   un tiempo (puedeMinutes to horas o dias) y el objeto puede seguir siendo
   accesible por SHA en la interfaz web aunque se borre del indice.
   Los clones existentes siguen teniendo los objetos en su `.git/objects`.
4. **El `.pyd`/dll no desaparece de la red al instante**: hay que pedir a
   GitHub que purgue la cache (soporte) si el objetivo es que el binario no
   sea descargable.
5. **Tags y refs**: `git filter-repo` reescribe tambien los tags; si hay
   tags firmados, quedan invalidos.
6. **`filter-repo` aborta si el repo tiene un remote**: hay que quitarlo
   antes (`git remote remove origin`) y volver a anadirlo despues.
7. **Riesgo de perder trabajo**: sin la copia de seguridad del paso 1, los
   commits originales no se recuperan.

## Alternativa sin reescribir (la recomendada si el repo no tiene forks)

Publicar una version nueva (0.2.0) con el arbol ya limpio y, si hace falta,
marcar el repo como "en mantenimiento". Los objetos antiguos siguen
descargables por SHA, asi que no cumple el objetivo de "que el binario no se
pueda obtener", pero no rompe a nadie.

## Decision tomada

NO reescribir sin orden explicita del usuario. El comando queda preparado
aqui. Los 60 commits y el historial actual siguen intactos.
