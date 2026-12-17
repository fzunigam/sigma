# MEMORY — Sigma

Memoria entre sesiones de desarrollo. La mantiene **Claude**, no se edita a mano. Cada entrada
lleva **fecha absoluta** y va en la sección que corresponde. Un hook global la inyecta al iniciar
sesión y, la primera vez que Claude va a cerrar, le pide revisar si hay algo nuevo que anotar.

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

## Patterns
<!-- Patrones técnicos y de trabajo que se repiten -->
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

## Decisions
<!-- Decisiones tomadas + el porqué, con fecha -->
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
- 2026-12-17 — **Fase 0 (prototipo visual 2.0) aprobada:** base = variante B (superficies
  escalonadas: barra lateral < lienzo < lista < inspector, paneles redondeados con sombra, pestañas
  segmentadas, campos siempre enmarcados, acento también en navegación activa) **pero con filas
  cómodas de 46 px y categoría como punto + texto** (de la A). Saldos de cuenta y deuda en texto
  neutro; verde/rojo solo en flujos y balances con signo. Categorías con 7 tonos que evitan
  verde, rojo y ámbar. Prototipo en el scratchpad de sesión (`fase0.html`), no en el repo.
- 2026-12-17 — **Privacidad del repo:** se mantiene el repo público con regla estricta de cero PII
  (sin archivos reales, datos personales ni menciones al autor). Al terminar Sigma 2.0 se evaluará
  migrar el código a repo privado + repo público de releases para conservar el auto-update.
- 2026-12-17 — **Fase 1 (2.0) aprobada visualmente** y trabajada en la rama `sigma-2.0`. Los
  alineados de página son ancho completo (sin `max-width`). `pending` y
  `review_status` son la misma marca mientras viva la conciliación 1.x (ver
  `docs/base-de-datos.md`); Reportes/Importar/Reglas no se muestran hasta que existan; las
  categorías archivadas conservan sus movimientos; los movimientos del registro rápido (`⌘N`) nacen
  confirmados. El usuario quiere ramas para versiones nuevas y merge a `main` solo cuando todo
  esté probado.
- 2026-12-17 — **Fase 2 (2.0) aprobada y cerrada en `sigma-2`:** importación de cartolas
  (`openpyxl` + `pdfplumber`, sin excluir `PIL` en `Sigma.spec` porque `pdfplumber` depende de
  Pillow), motor de reglas y sugerencia en Inspector. Capturas confiables en esta máquina vía
  Chrome headless con CDP (`websockets` + `Page.captureScreenshot`) cuando `CGWindowListCreateImage`
  devuelve negro.
- 2026-12-17 — **Fase 3 (2.0) cerrada en `sigma-2`:** gráficos en
  SVG propio sin `recharts` (ADR 0009: colores por variables CSS, nunca verde/rojo, bundle chico);
  CSV con `;` y BOM (Excel en español), guardado desde Python con diálogo nativo porque WKWebView no
  descarga; conciliación por cuenta (ADR 0008) con ajuste explícito «Ajuste de conciliación» dentro
  de la misma transacción; los traspasos no guardan `reconciliation_id`; Resumen ya no tiene
  formulario (se registra con `⌘N`); atajos Reportes `⌘4`, Importar `⌘5`, Reglas `⌘6`.
- 2026-12-17 — **Fase 4 (2.0) aprobada y lanzada como `v2.0.0`:**
  vincular traspasos (ADR 0010: conserva ambos hashes, `linked=1`, batch NULL; deshacer una
  importación no deshace vínculos), recurrentes detectados (ADR 0011, `services/recurring.py`
  separado de `reports.py` por tamaño; atajo `⌘7`), bienvenida con primeros pasos, menú Ayuda con
  atajos, foco/Escape en diálogos. Esquema v8 verificado con una copia de una base v1.x (saldos y
  conteos idénticos). Código muerto de 1.x retirado (`/pending`, `forget_database`). Al capturar con
  CDP: las expresiones de `Runtime.evaluate` deben devolver primitivos (no nodos DOM).
- 2026-12-17 — **Soporte de Windows desde el mismo código y release:** se añade build nativo de
  Windows (`Sigma-Windows-x64.zip`, `onedir` portátil con PyInstaller usando el mismo `Sigma.spec`
  y actualización automática en sitio vía PowerShell). Un solo tag `vX.Y.Z` compila y publica
  macOS y Windows en paralelo en GitHub Actions; CI corre en matriz `[macos-latest, windows-latest]`.
