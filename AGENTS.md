# Sigma

Aplicación de escritorio para macOS y Windows que registra finanzas personales. Un solo usuario,
un solo archivo `.db` SQLite que elige la persona, sin servidor ni cuentas en la nube; los montos
son pesos enteros (CLP).

**La regla que manda sobre todas las demás: si una función hace que la aplicación sea más difícil
de usar, no va.** Sigma ya fue una herramienta que creció hasta volverse incómoda; la versión 1.0
existe para revertir eso.

Backend Python 3.12 + FastAPI (solo `127.0.0.1`, rutas `/api` en `src/sigma/routers/`) y
ventana nativa con pywebview (WKWebView en macOS, Edge WebView2 en Windows; `bridge.py` expone
diálogos nativos a JS). Interfaz en Vite + React 18 + TypeScript estricto + Tailwind v4 + TanStack
Query + cmdk. PyInstaller (`Sigma.spec` único) empaqueta macOS (`dist/Sigma.app`) y Windows
(`dist/Sigma/Sigma.exe` y `Sigma-Setup.exe`) desde el mismo código y el mismo tag `vX.Y.Z`.
No hay CLI, no hay paquete en PyPI, no hay build de Linux. Ver `docs/README.md` para la
documentación técnica.

## Comandos

```bash
make install   # dependencias de Python y de la interfaz
make dev       # abrir la aplicación
make check     # lint + tests + build web (esto es lo que corre CI)
make app       # construir dist/Sigma.app
```

Para trabajar en la interfaz con recarga en caliente: `make api` en una terminal y
`cd web && npm run dev` en otra.

## Reglas de trabajo

**Idioma.** Todo lo que ve el usuario va en español, sin jerga: "Gasto", "Saldo", "Conciliar".
El código, los identificadores, los comentarios y los mensajes de commit van en inglés. La
documentación de `docs/` va en español.

**Mensajes de error.** Los que lanza `sigma.db.errors` se muestran tal cual en la interfaz.
Escríbelos en español, dirigidos a la persona, y di qué hacer: `"Saldo insuficiente en 'Efectivo'.
Disponible: 20000, necesario: 35000."`, no `"insufficient funds"`.

**Base de datos.** El archivo puede estar en una carpeta sincronizada (Drive, Dropbox). Por eso:
sin WAL, conexiones cortas, y respaldo antes de abrir. Todo eso vive en `sigma/db/connection.py`
y no debe eludirse abriendo `sqlite3.connect` por fuera.

**Interfaz.** Sigue `docs/interfaz.md`. Lo importante: verde y rojo son exclusivamente el signo
del dinero, nunca decoración ni estados; todos los montos pasan por el componente `Money`; ningún
archivo debería superar ~300 líneas. El estado del servidor vive en react-query
(`lib/queries.ts`): no se copia a estado local ni se recarga a mano.

**Identidad visual.** Los neutros son grafito (tono 268): nada de grises puros ni colores
literales, solo los tokens de `web/src/styles.css`. El logo es la Σ tipográfica sobre cuadrado
grafito; dentro de la app se dibuja solo con el componente `Logo`, nunca con la letra Σ ni con una
imagen, y nunca en verde, rojo, ámbar o el acento. El original es `assets/logo.svg`; si cambia,
cambia también `Logo.tsx` y se corre `make logo`. Reglas completas en `docs/interfaz.md`
("Identidad visual") y el porqué en `docs/decisiones/0007-identidad-visual.md`.

**Tests.** Cada cambio de comportamiento en `sigma/db/` o en `sigma/routers/` necesita un test en
`tests/` (pytest, sin dependencias entre archivos). Mientras trabajas, corre los tests de lo que
tocaste; `make check` completo va una vez, antes del commit o del PR. No lo repitas si nada cambió
desde entonces: CI lo vuelve a correr, y el hook Stop revisa lo que quede sin commitear. En lo que
puede dañar datos (esquema, saldos, importaciones, respaldos) revisa todo lo que haga falta.

**Privacidad (cero PII).** El repositorio es público y open source. Nunca se sube nada personal:
ni archivos reales (cartolas `.xlsx`/`.pdf`/`.csv`, bases `.db`), ni saldos, números de cuenta o
tarjeta, RUT, correos, nombres propios, menciones al autor ni rutas personales (`/Users/...`).
Esto aplica a código, tests, fixtures, documentación, `MEMORY.md` y mensajes de commit. Los tests
de importación usan exclusivamente datos sintéticos.

**Changelog.** Registra los cambios que se notan al usar la aplicación en `CHANGELOG.md`, bajo
`[Unreleased]`, usando Added / Changed / Removed / Fixed. Los refactors internos no van.

**Versiones.** Al publicar una versión (`vX.Y.Z`), sigue `.claude/skills/release/SKILL.md` (`main` requiere PR).

## Fuera de alcance

Multi-moneda, presupuestos, sincronización propia, Linux/móvil y volver a publicar en PyPI. Si algo
de esto parece necesario, discútelo antes de escribir código.

## Memoria

`MEMORY.md`, en la raíz, guarda lo que no vive en otro documento: preferencias, correcciones,
patrones de trabajo y decisiones del tipo "no volver a proponer".

- Al iniciar sesión, léela. Los hooks del repo en `.claude/settings.json` (`.claude/hooks/cerebro.py`
  `load` en SessionStart y `check` en Stop) la cargan y piden revisarla al cerrar.
- Registra apenas aparezca una corrección, una decisión con su porqué, una preferencia explícita o
  un patrón, en su sección y con fecha absoluta.
- Lo que ya está en este archivo, en `docs/`, en el changelog o en git no se duplica allí.
- El repo es público: nada de saldos, cuentas reales ni rutas personales.
