# Desarrollo

## Requisitos

- macOS
- Python 3.12
- Node 20 o superior

## Puesta en marcha

```bash
make install     # dependencias de Python y de la interfaz
make dev         # compila la interfaz si falta y abre la aplicación
```

## Trabajar en la interfaz

Para tener recarga en caliente, en dos terminales:

```bash
make api                      # backend en http://127.0.0.1:8765, con reload
cd web && npm run dev         # interfaz en http://127.0.0.1:5173
```

Vite redirige `/api` al backend. La única diferencia con la aplicación real es que en el navegador
no existe el puente nativo: donde deberían aparecer los diálogos de archivo de macOS, la pantalla
de bienvenida muestra un campo de texto para escribir la ruta a mano.

## Verificar

```bash
make check       # lint (ruff + tsc), tests y build web; es lo mismo que corre CI
make test
make lint
```

Los tests usan bases de datos temporales y una carpeta de ajustes aislada mediante la variable
`SIGMA_SETTINGS_DIR`. Nunca tocan tu base real.

## Empaquetar

```bash
make app         # → dist/Sigma.app
```

El script compila la interfaz, genera el icono `.icns` desde `web/public/logo.png` y llama a
PyInstaller con `Sigma.spec`.

El dibujo original del ícono es `assets/logo.svg`. Si lo cambias, regenera el PNG con
`make logo` (necesita `rsvg-convert`: `brew install librsvg`) y commitea los dos archivos. Si cambian
el margen o las esquinas del cuadrado, ajusta también las medidas de `scripts/windows_icon.py`.

**Constrúyelo en un entorno virtual limpio.** PyInstaller recorre todo lo que sea importable, así
que si tu entorno tiene numpy, Jupyter o similares, se van al bundle. `Sigma.spec` los excluye
explícitamente por eso mismo; si aparece una dependencia pesada nueva, agrégala a `EXCLUDES`.

**El bundle sale solo para la arquitectura donde se construye.** PyInstaller no arma binarios
universales aquí, así que compilar en un Mac con Apple Silicon produce una app que no abre en un
Mac Intel. La release se construye en un runner Apple Silicon y el archivo publicado se llama
`Sigma-AppleSilicon.app.zip` para que se note antes de descargarlo.

## Firma y Gatekeeper

Sigma no está firmada con una cuenta de desarrollador de Apple ni notarizada. PyInstaller le pone
una firma *ad-hoc*, que es lo mejor disponible sin pagar la cuenta, y tiene dos consecuencias:

- Quien la descargue verá un aviso la primera vez y tendrá que aprobarla en **Ajustes del Sistema
  → Privacidad y seguridad → Abrir de todos modos**. El atajo de clic derecho → *Abrir* dejó de
  funcionar en macOS Sequoia; las instrucciones del README y de las notas de release ya no lo
  mencionan.
- Si el sello de la firma se rompe, macOS dice que la app **está dañada** y no ofrece ninguna
  salida. Por eso la release verifica con `codesign --verify --deep --strict` dos veces: sobre
  `dist/Sigma.app` recién construida y sobre una copia extraída del zip que va a publicar. El
  archivo se comprime con `ditto`, no con `zip`, porque `zip` aplana los enlaces simbólicos del
  bundle y rompe justamente ese sello.

Para probar el aviso como lo ve quien descarga, marca una copia con la cuarentena a mano:

```bash
xattr -w com.apple.quarantine "0081;00000000;Safari;" /Applications/Sigma.app
```

## Estructura de los tests

| Archivo | Qué cubre |
|---|---|
| `test_accounts.py` | Crear, editar, renombrar y eliminar cuentas |
| `test_movements.py` | Gastos, ingresos, transferencias, saldos y listados |
| `test_claims.py` | Las rendiciones: marcar, rendir, deshacer, y su independencia de saldos, revisión y conciliación |
| `test_debts.py` | Me deben: anotar, corregir, pagar y eliminar, sin cambiar nada más |
| `test_reconciliations.py` | La conciliación por cuenta: saldo a una fecha, diferencia (débito y tarjeta), ajustes e historial |
| `test_reports.py` | Reportes (serie mensual, patrimonio, categorías, comercios), exportación CSV y sus rutas |
| `test_bridge.py` | Guardar el CSV desde el diálogo nativo (con una ventana simulada) |
| `test_schema.py` | Creación del esquema y migración desde el formato anterior |
| `test_settings.py` | Ajustes de la aplicación y recientes |
| `test_database_file.py` | Abrir, crear, respaldar, restaurar y bloquear el archivo |
| `test_preferences.py` | Preferencias guardadas dentro del `.db` |
| `test_api.py` | Todas las rutas HTTP, con `TestClient` |

Las fixtures compartidas (`db`, `wallet`, `card`) están en `tests/conftest.py`.

## Publicar una versión

1. Crear una rama desde `origin/main` (`main` requiere PR con CI en verde).
2. Subir la versión en `pyproject.toml` y en `src/sigma/__init__.py`. `Sigma.spec` y `scripts/sigma.iss`
   la leen de ahí, no hay que tocarlos.
3. Cerrar la sección `[Unreleased]` del `CHANGELOG.md` con la fecha.
4. `make check`, abrir PR a `main` y esperar que pasen `test (macos-latest)` y `test (windows-latest)`.
5. Tras fusionar el PR, actualizar `main`, etiquetar y empujar: `git tag vX.Y.Z && git push origin vX.Y.Z`.
6. Reconstruir e instalar la app local (`make app` y reemplazar `/Applications/Sigma.app`).

El resto lo hace `.github/workflows/release.yml`: construye las apps de macOS y Windows, verifica
los artefactos y crea la release de GitHub. No hay que subir nada a mano, y la aplicación no se
distribuye por PyPI ni por ningún índice.
