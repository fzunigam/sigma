# Arquitectura

## Qué es Sigma

Una aplicación de escritorio para macOS, de un solo usuario, que registra gastos, ingresos y
transferencias entre cuentas propias. Todos los datos viven en un archivo `.db` que el usuario
elige y puede dejar en una carpeta de Google Drive para que quede respaldado.

No hay servidor propio ni cuentas de usuario. La única petición que sale de `127.0.0.1` es el
chequeo de versión nueva contra la API pública de GitHub (`sigma/updates.py`): no manda nada, y
si falla —sin conexión, GitHub caído— se reporta como "no hay novedad" y la aplicación sigue
funcionando igual. Todo lo demás ocurre en la máquina.

## Las tres piezas

```
┌─────────────────────────────────────────────┐
│  Ventana nativa (pywebview / WKWebView)     │
│  ┌───────────────────────────────────────┐  │
│  │  Interfaz  React + Vite               │  │
│  └───────────────┬───────────────────────┘  │
└──────────────────┼──────────────────────────┘
                   │ HTTP a 127.0.0.1:<puerto libre>
┌──────────────────┼──────────────────────────┐
│  API  FastAPI    ▼                          │
│  ┌───────────────────────────────────────┐  │
│  │  sigma/db/   acceso a datos           │  │
│  └───────────────┬───────────────────────┘  │
└──────────────────┼──────────────────────────┘
                   ▼
            archivo .db elegido
```

`sigma/main.py` levanta el servidor en un hilo, pide un puerto libre al sistema operativo y abre
la ventana apuntando a él. Cuando la ventana se cierra, el proceso termina.

## Por qué un servidor local en vez de llamadas directas

La interfaz corre dentro de un WKWebView, así que necesita hablar HTTP con algo. Un servidor
FastAPI local es la forma más simple de darle acceso a SQLite sin inventar un protocolo propio, y
además permite desarrollar la interfaz en el navegador con recarga en caliente (`make api` +
`npm run dev`).

El costo es un puerto abierto en loopback mientras la aplicación está viva. Se pide libre al
sistema en cada arranque, así que dos ventanas nunca chocan.

## Capas

**`sigma/db/`** — Todo el acceso a datos, un módulo por tema: `accounts`, `movements`,
`transfers`, `reconciliations`, `preferences`. Cada función recibe la ruta del archivo de forma
explícita y abre su propia conexión corta a través de `connection.py`. No hay conexión global ni
ORM. La lista combinada de movimientos y traspasos —la que lee la interfaz— vive en `movements`,
porque es una sola consulta que une ambas tablas.

**`sigma/services/`** — Lógica que combina varias tablas sin ser acceso a datos puro: la
importación de cartolas, el motor de reglas, `reports` (flujo mensual, patrimonio reconstruido
mes a mes, categorías, comercios y CSV), `transfer_matcher` (detecta y vincula las dos mitades de
un traspaso entre cuentas) y `recurring` (detecta cobros que se repiten cada mes). Salvo la
vinculación, son consultas de solo lectura. Ver
[0010](decisiones/0010-vincular-traspasos.md) y
[0011](decisiones/0011-gastos-recurrentes.md).

**`sigma/database.py`** — El ciclo de vida del *archivo*: crear, abrir, migrar, restaurar. Aquí
viven las reglas de seguridad para carpetas sincronizadas, en un solo lugar.

**`sigma/api.py` y `sigma/routers/`** — Traducen HTTP a llamadas de `sigma/db/` (un router por tema; `api.py` los arma y maneja los errores). No tiene lógica de negocio propia,
salvo resolver la cuenta por defecto cuando la interfaz no manda una.

**`sigma/updates.py`** — Pregunta a GitHub cuál es la última versión publicada. Vive aparte y en
su propia ruta (`GET /api/update`) para que el arranque nunca espere a la red: la interfaz lo
pide por su cuenta, una vez, y lo ignora si falla.

**`sigma/installer.py`** — Instala esa versión sobre la que está corriendo. Descarga, verifica
firma y versión, y deja el reemplazo en manos de un script suelto que espera a que el proceso
termine. Ver **Actualización** más abajo.

**`web/src/`** — `lib/` (cliente HTTP, formato, puente nativo), `components/` (piezas
reutilizables) y `views/` (una por pantalla). El estado vive en `App.tsx` y baja por props; no
hay librería de estado porque no hace falta.

## Modelo de datos

Las tablas principales y un diccionario de configuración. El detalle está en
[base-de-datos.md](base-de-datos.md).

- **accounts** — de saldo (`debit`) o tarjeta de crédito (`credit`, con cupo).
- **movements** — gastos e ingresos. Nacen "pendientes de conciliar".
- **transfers** — plata que se mueve entre cuentas propias; no es gasto ni ingreso.
- **recurring_marks** — lo que la persona confirmó o descartó entre los cobros recurrentes
  detectados. Es lo único que se guarda; la detección se calcula al pedirla.
- **reconciliations** — el cierre de una cuenta contra el saldo del banco, con el vínculo a los
  movimientos que selló.
- **claims** — rendiciones: los movimientos marcados «por rendir» que se cerraron juntos para pedir
  su devolución. Independientes de revisar y de conciliar.
- **debts** — lo que otras personas le deben a quien usa Sigma. Un registro suelto, sin vínculo con
  ninguna otra tabla.
- **meta** — versión del esquema y cuentas por defecto.

Los montos son enteros en pesos chilenos. No hay decimales porque el peso no los usa, y los
enteros no acumulan error.

## Invariantes

1. Los saldos se actualizan al escribir el movimiento, no se recalculan al leer.
2. Eliminar un registro revierte exactamente el cambio que hizo al saldo.
3. Nada se borra de verdad: todo lleva `deleted_at`.
4. Un gasto nunca puede dejar una cuenta de saldo en negativo ni pasarse del cupo de una tarjeta.
5. Una conciliación o una rendición conserva las cifras que registró aunque después se editen sus
   movimientos: es una foto de lo que era cierto en ese momento.
6. Los reportes solo leen `movements`: los traspasos nunca son ingreso ni gasto, y lo borrado
   nunca cuenta.

## Actualización

Sigma se distribuye como un `.zip` en GitHub Releases, así que se encarga ella misma de
reemplazarse:

1. `updates.py` pregunta a GitHub cuál es la última versión. El resultado bueno se guarda seis
   horas; el fallido no se guarda, para que conectarse después de abrir la aplicación se note.
2. Si el usuario confirma, `installer.py` descarga el `.zip`, lo expande con `ditto` —no con un
   unzip cualquiera, que aplana los symlinks del bundle— y comprueba dos cosas antes de seguir:
   que la firma valide (`codesign --verify --deep --strict`) y que la versión del bundle sea la
   que la release prometía.
3. Escribe un script en la carpeta temporal y lo lanza suelto, en su propia sesión. La ventana se
   cierra desde `bridge.quit()`.
4. El script espera a que el proceso muera —si sigue vivo a los veinte segundos, se rinde sin
   tocar nada—, mueve el bundle viejo dentro de la carpeta temporal, copia el nuevo en su lugar y
   abre Sigma. Si la copia falla, devuelve el viejo a su sitio y lo abre igual.

El bundle anterior se queda en la carpeta temporal hasta que macOS la limpie, no se borra. El
razonamiento completo está en
[decisiones/0004-actualizacion-desde-la-app.md](decisiones/0004-actualizacion-desde-la-app.md).

## Qué se sacó en la 1.0

La interfaz de línea de comandos (21 comandos), el bot de Telegram, los respaldos en ZIP con
CSVs, el symlink a `/usr/local/bin` y la publicación en PyPI. Cada una de esas piezas agregaba
superficie que mantener sin hacer más fácil registrar un gasto.

Ver [decisiones/0001-app-de-escritorio-sin-cli.md](decisiones/0001-app-de-escritorio-sin-cli.md).
El actualizador también se sacó ahí —era `pip install --upgrade` desde la terminal— y volvió en
otra forma con [0004](decisiones/0004-actualizacion-desde-la-app.md).
