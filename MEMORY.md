# MEMORY — Sigma

Memoria entre sesiones de desarrollo. La mantiene **Claude**, no se edita a mano. Cada entrada
lleva **fecha absoluta** y va en la sección que corresponde. El hook `.claude/hooks/cerebro.py` la
inyecta al iniciar sesión y pide revisar si hay algo nuevo que anotar al cerrar.

**Qué va aquí y qué no.** Solo lo que no vive en otro lugar: preferencias, correcciones, patrones
de trabajo y decisiones del tipo "no volver a proponer". Lo que ya está en `AGENTS.md`, `docs/`,
`CHANGELOG.md` o el historial de git **no se duplica**: se actualiza en su documento. **El repo
es público:** nada de saldos, nombres de cuentas reales ni rutas personales. Cuando pase de ~40
entradas, reorganizar (agrupar, archivar lo viejo).

## Preferences
<!-- Cómo le gusta trabajar al usuario: formato, tono, herramientas -->
- 2026-10-26 — **Cambios visuales: mostrar antes de commitear.** Antes de hacer commit/tag de una
  versión con cambios de interfaz, el usuario quiere ver capturas y aprobar. Preparar todo
  (código, docs, changelog), mostrar, y recién con su visto bueno subir versión y commitear.
- 2026-10-26 — **Para decisiones de diseño, prefiere ver opciones dibujadas** (lienzo con
  variantes lado a lado) antes que descripciones.

## Corrections
<!-- Errores que ya me corrigieron. No repetirlos. -->
- 2026-12-26 — **Rendir no es conciliar.** Rendir es marcar gastos e ingresos para pedir su
  devolución en otro lado, y para el usuario es una función fundamental. Se perdió en 2.0 por
  confundirla con la conciliación; no fusionarla ni retirarla (`docs/decisiones/0012-rendiciones.md`).

## Patterns
<!-- Patrones técnicos y de trabajo que se repiten -->
- 2026-12-26 — **Puede haber otra conversación trabajando en esta misma carpeta.** Si al empezar hay
  cambios sin commitear recién editados, revisar los hilos activos y trabajar en un `git worktree`
  propio, con `PYTHONPATH=<worktree>/src` (la instalación editable apunta a la carpeta principal).
- 2026-12-26 — **Fixtures de cartolas PDF deben replicar geometría real de columnas, no solo texto
  plano.** `pdfplumber.extract_text()` usa `x_tolerance=3` por defecto y pega columnas separadas por
  `<= 3 pt` (como fecha y descripción en cartolas Santander generadas por Altiuz/iText). Un fixture
  con líneas de texto plano pasó todos los tests mientras fallaba con PDFs reales.
- 2026-12-26 — **Antes de mergear un arreglo hecho con cartolas reales, cruzar el diff con los tokens
  del PDF** (comercios, fechas, montos): se colaron en comentarios y fixtures. Y si `main` publicó
  versión entretanto, revisar que el changelog no haya quedado dentro de la versión ya publicada.
- 2026-12-26 — **Dependencia nueva de Python: abrir la app empaquetada antes del commit.** Los tests y
  CI no la ejecutan. `fpdf2` pasaba todo y `dist/Sigma.app` no arrancaba, porque importa `unittest`
  y `Sigma.spec` lo excluía.
- 2026-12-26 — **`fixed` dentro de una vista queda atrapado en su bloque:** la animación `stagger`
  deja un `transform` que crea contexto de apilamiento. Los overlays van por portal a `body`.
- 2026-10-26 — **Quitar una función ya publicada exige una migración, no un revert.** El archivo
  del usuario queda en el `schema_version` de la versión más nueva que lo abrió, y el código viejo
  lo rechaza ("versión más nueva"). Se sube `SCHEMA_VERSION` con un paso que deshace el anterior;
  el paso viejo queda vacío para los archivos que nunca lo tuvieron. Probar siempre contra una
  **copia** de la base real (en el scratchpad), nunca contra el original.
- 2026-10-26 — **`rtk find` no acepta `-exec`, `-not` ni predicados compuestos.** Usar
  `/usr/bin/find` directo para eso.
- 2026-10-26 — **`CLAUDE.md` es un symlink a `AGENTS.md`**: las ediciones van a `AGENTS.md`.
- 2026-10-26 — **Capturas de la app sin tocar la base real:** lanzar
  `dist/Sigma.app/Contents/MacOS/Sigma` con `SIGMA_SETTINGS_DIR` en el scratchpad, crear una
  base demo por la API y capturar con Chrome headless (`--screenshot`) contra el puerto que
  muestra `lsof`. `screencapture` falla: la terminal no tiene permiso de grabar pantalla.
- 2026-10-26 — **Capturas de la ventana real (con vibrancy y todas las pestañas):** script en el
  scratchpad que envuelve `webview.start`, navega con el evento `sigma:command` vía
  `evaluate_js` y captura la propia ventana con `Quartz.CGWindowListCreateImage(...,
  windowNumber)` desde el hilo principal. No pide permiso de grabación (es la ventana propia) y
  muestra lo que Chrome headless no puede: el material nativo.
- 2026-10-26 — **Verificar cambios de la ventana nativa (AppKit) sin capturas:** un script en el
  scratchpad que envuelve `webview.start`, espera unos segundos y, vía `AppHelper.callAfter`,
  inspecciona `window.native` (styleMask, `hitTest_` sobre el marco) y luego hace `destroy()`.
  Ojo: pywebview pone el WKWebView como content view recién al terminar la primera carga
  (evento `loaded`), así que lo que se agregue antes queda tapado.

- 2026-12-26 — **`pywebview` en macOS (`cocoa.py`): `maximized=True` usa `screen.frame()` en el
  origen `(0, 0)`**, no `visibleFrame()`. Para abrir ocupando la pantalla útil respetando barra de
  menú, Dock y monitores secundarios, usar `maximized=True` solo en Windows y en macOS ajustar el
  `NSWindow` a `screen.visibleFrame()` en `before_show`.
- 2026-12-26 — **Lo que lanza procesos en Windows se prueba en Windows de verdad, no con `Popen`
  simulado.** La actualización pasaba los tests y nunca funcionó: `DETACHED_PROCESS` hace que
  `powershell.exe` salga con código 0 sin correr el script. Sin un Windows a mano, sirve una rama
  temporal con un workflow que instale `Sigma-Setup.exe`, abra el acceso directo, llame a la API
  local (puerto con `psutil`) y cierre con `taskkill` sin `/F`. El puerto CDP de WebView2 por
  variable de entorno no respondió. `pytest` en ese runner tarda ~5 min: es normal, no está colgado.

## Decisions
<!-- Decisiones tomadas + el porqué, con fecha -->
- 2026-12-26 — **Compras en cuotas: no priorizar ni volver a proponer**, porque no se usan.
  Límite conocido del importador: cuotas con la misma fecha y monto se toman como duplicadas.
- 2026-10-26 — **Se retiran las inversiones** (salieron en 1.3.0; no resultaron como se
  esperaba). Detalle en `docs/decisiones/0006-retirar-inversiones.md`. El trabajo sin publicar
  quedó en la rama `archive/inversiones-wip`. No volver a proponer multi-moneda ni inversiones
  salvo que el usuario lo pida.
- 2026-12-17 — **Dirección acordada para Sigma 2.0:** upgrade progresivo manteniendo la estética
  grafito (tono 268, temas oscuro y claro), velocidad, local-first en un solo `.db`, interfaz en
  español y código en inglés. Se adopta layout Master-Detail, categorías planas opcionales,
  reportes, conciliación bancaria por cuenta y automatización por importación de cartolas
  (Santander Cuenta Corriente `.xlsx`, Santander Tarjeta de Crédito `.pdf` y BancoEstado CuentaRUT
  `.xlsx`) + motor de reglas; sin IMAP ni Apple Pay Shortcuts por ahora.
- 2026-12-17 — **Fase 0 (prototipo visual 2.0) aprobada:** variante B (superficies escalonadas
  barra lateral < lienzo < lista < inspector, paneles redondeados con sombra, pestañas segmentadas,
  campos enmarcados, acento en navegación activa) **con filas de 46 px y categoría como punto + texto**.
  Saldos en texto neutro; verde/rojo solo en flujos/balances con signo; categorías sin verde ni rojo
  (los 7 tonos iniciales pasaron a 12 el 2026-12-26). Prototipos HTML van en el scratchpad de sesión, no en el repo.
- 2026-12-17 — **Privacidad del repo:** se mantiene el repo público con regla estricta de cero PII
  (sin archivos reales, datos personales ni menciones al autor). Al terminar Sigma 2.0 se evaluará
  migrar el código a repo privado + repo público de releases para conservar el auto-update.
- 2026-12-17 — **Fase 1 (2.0):** alineados ancho completo (sin `max-width`), `pending` y
  `review_status` comparten marca mientras viva la conciliación 1.x (`docs/base-de-datos.md`),
  categorías archivadas conservan movimientos y `⌘N` nace confirmado. Ramas para versiones nuevas y
  merge a `main` solo cuando todo esté probado.
- 2026-12-17 — **Fase 2 (2.0) aprobada y cerrada en `sigma-2`:** importación de cartolas
  (`openpyxl` + `pdfplumber`, sin excluir `PIL` en `Sigma.spec` porque `pdfplumber` depende de
  Pillow), motor de reglas y sugerencia en Inspector. Capturas confiables en esta máquina vía
  Chrome headless con CDP (`websockets` + `Page.captureScreenshot`) cuando `CGWindowListCreateImage`
  devuelve negro.
- 2026-12-17 — **Fase 3 (2.0):** gráficos en SVG propio sin `recharts` (ADR 0009); CSV con `;`
  y BOM guardado desde Python con diálogo nativo porque WKWebView no descarga; conciliación por
  cuenta (ADR 0008) con «Ajuste de conciliación» en la misma transacción; traspasos no guardan
  `reconciliation_id`.
- 2026-12-17 — **Fase 4 (2.0, `v2.0.0`):** vincular traspasos (ADR 0010: conserva hashes,
  `linked=1`, `batch=NULL`, deshacer importación no deshace vínculos); recurrentes (ADR 0011,
  `services/recurring.py`). Esquema v8 verificado con copia de base v1.x. Al capturar con CDP,
  `Runtime.evaluate` debe devolver primitivos (no nodos DOM).
- 2026-12-17 — **Soporte de Windows desde el mismo código y release:** se añade build nativo de
  Windows (`Sigma-Windows-x64.zip`, `onedir` portátil con PyInstaller usando el mismo `Sigma.spec`
  y actualización automática en sitio vía PowerShell). Un solo tag `vX.Y.Z` compila y publica
  macOS y Windows en paralelo en GitHub Actions; CI corre en matriz `[macos-latest, windows-latest]`.
