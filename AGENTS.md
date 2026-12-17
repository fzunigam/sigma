# Sigma

Aplicación de escritorio para macOS y Windows que registra finanzas personales. Un solo usuario,
un solo archivo de datos, sin servidor ni cuentas en la nube.

**La regla que manda sobre todas las demás: si una función hace que la aplicación sea más difícil
de usar, no va.** Sigma ya fue una herramienta que creció hasta volverse incómoda; la versión 1.0
existe para revertir eso.

## Stack real

| Capa | Qué es |
|---|---|
| Datos | SQLite, montos en pesos enteros, un archivo `.db` que el usuario elige |
| Backend | Python 3.12 + FastAPI, escuchando solo en `127.0.0.1` |
| Ventana | pywebview (WKWebView en macOS, Edge WebView2 en Windows) |
| Interfaz | Vite + React 18 + TypeScript estricto + Tailwind v4 + TanStack Query + cmdk |
| Empaquetado | PyInstaller (`Sigma.spec` único) → `dist/Sigma.app` (macOS) y `dist/Sigma/Sigma.exe` (Windows) |

No hay CLI, no hay paquete en PyPI, no hay build de Linux. Ambas plataformas salen del mismo código
y del mismo release en GitHub al empujar un solo tag `vX.Y.Z`.

## Estructura

```
src/sigma/
  main.py          Arranque: servidor en un hilo + ventana nativa
  api.py           Arma la app: errores, routers y archivos estáticos
  routers/         Rutas HTTP (todo bajo /api), un módulo por tema
  database.py      Ciclo de vida del archivo .db: crear, abrir, migrar, restaurar
  settings.py      Ajustes de la app (ruta del .db, recientes, tema)
  bridge.py        Diálogos nativos de archivo expuestos a JavaScript
  db/              Acceso a datos, un módulo por tema
  services/        Lógica que cruza tablas: importación, reglas, reportes, traspasos, recurrentes
web/src/
  lib/             api, queries (react-query), format, period, bridge, types
  components/      Piezas reutilizables
  views/           Una por pantalla
tests/             pytest, sin dependencias entre archivos
docs/              Ver docs/README.md
```

## Comandos

```bash
make install   # dependencias de Python y de la interfaz
make dev       # abrir la aplicación
make check     # lint + tests (esto es lo que corre CI)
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

**Tests.** Cada cambio de comportamiento en `sigma/db/` o en `sigma/routers/` necesita un test. La
suite corre en menos de dos segundos; no hay excusa para no ejecutarla.

**Privacidad (cero PII).** El repositorio es público y open source. Nunca se sube nada personal:
ni archivos reales (cartolas `.xlsx`/`.pdf`/`.csv`, bases `.db`), ni saldos, números de cuenta o
tarjeta, RUT, correos, nombres propios, menciones al autor ni rutas personales (`/Users/...`).
Esto aplica a código, tests, fixtures, documentación, `MEMORY.md` y mensajes de commit. Los tests
de importación usan exclusivamente datos sintéticos.

**Changelog.** Registra los cambios que se notan al usar la aplicación en `CHANGELOG.md`, bajo
`[Unreleased]`, usando Added / Changed / Removed / Fixed. Los refactors internos no van.

**Versiones.** Al publicar una versión (tag `vX.Y.Z` en GitHub): sube `version` en `pyproject.toml`
y `__version__` en `src/sigma/__init__.py`, y mueve `[Unreleased]` del changelog a esa versión con
la fecha del día. Además, **reconstruye e instala la app local** (`make app`, reemplazar
`/Applications/Sigma.app`) para que quede en la misma versión que el tag. `~/Library/Application
Support/Sigma/settings.json` vive fuera del `.app`, así que reinstalar no toca la base de datos
elegida ni el tema — no hay que hacer nada especial para conservarlos.

## Fuera de alcance

Multi-moneda, presupuestos, sincronización propia, Linux/móvil y volver a publicar en PyPI. Si algo
de esto parece necesario, discútelo antes de escribir código.

## Memoria

`MEMORY.md`, en la raíz, guarda lo que no vive en otro documento: preferencias, correcciones,
patrones de trabajo y decisiones del tipo "no volver a proponer".

- Al iniciar sesión, léela. Los hooks globales de `~/.claude/hooks/` (`memory-load.sh` en
  SessionStart, `memory-update-prompt.sh` en Stop) la cargan y piden revisarla al cerrar; los
  detectan porque buscan un `MEMORY.md` subiendo desde el directorio de trabajo.
- Registra apenas aparezca una corrección, una decisión con su porqué, una preferencia explícita o
  un patrón, en su sección y con fecha absoluta.
- Lo que ya está en este archivo, en `docs/`, en el changelog o en git no se duplica allí.
- El repo es público: nada de saldos, cuentas reales ni rutas personales.
