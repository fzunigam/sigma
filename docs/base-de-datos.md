# Base de datos

## El archivo

Todos tus datos están en un archivo `.db` que eliges tú. La aplicación recuerda cuál es en
`~/Library/Application Support/Sigma/settings.json`, junto con los últimos cinco usados y el tema.

Las **cuentas por defecto** no se guardan ahí sino dentro del propio `.db`, en la tabla `meta`.
Así, si copias el archivo a otro computador, se lleva su configuración puesta.

## Guardarlo en Google Drive

Es el uso previsto: eliges un archivo dentro de la carpeta local de Drive y el servicio lo
sincroniza solo. Pero SQLite en una carpeta sincronizada tiene un riesgo real —el cliente de
sincronización puede subir el archivo mientras se está escribiendo— así que Sigma toma cuatro
medidas, todas en `sigma/db/connection.py`:

**Sin WAL.** El modo por defecto de SQLite deja archivos `-wal` y `-shm` al lado de la base.
Drive los sincroniza por separado y fuera de orden, y una base sin su WAL correspondiente queda
inconsistente. Sigma usa `journal_mode = DELETE`, que no deja nada al lado.

**`synchronous = FULL`.** Cada escritura llega al disco antes de que la operación termine, así
el cliente de sincronización nunca ve un estado a medias.

**Conexiones cortas.** Se abre una conexión por operación y se cierra enseguida. La ventana en
que el archivo está ocupado dura milisegundos.

**Respaldo antes de abrir.** Ver más abajo.

Aun así, la regla de oro es la de siempre: **no tengas Sigma abierto en dos computadores a la
vez.** Para eso está el aviso de bloqueo.

## Respaldos automáticos

Sigma guarda una copia en `.sigma-backups/`, dentro de la misma carpeta, con la fecha y hora en el
nombre. Se conservan las últimas 10.

Se hace en dos momentos:

- **Al abrir la aplicación**, como máximo una vez al día. Sin el límite, abrir Sigma diez veces en
  una tarde borraría diez días de historial.
- **Al elegir un archivo en el diálogo** (abrir otra base, restaurar), siempre. Es una acción
  deliberada y conviene tener el punto de retorno exacto.

La copia se hace con la API de respaldo de SQLite, no con `cp`, así que es consistente aunque algo
más esté escribiendo en ese momento.

Se restauran desde **Ajustes → Respaldos automáticos**. Antes de reemplazar la base activa, Sigma
respalda el estado actual, así que restaurar también se puede deshacer.

## Aviso de bloqueo

Al abrir una base, Sigma escribe un archivo `<nombre>.db.lock` con el nombre del equipo y el
número de proceso. Si al abrir encuentra un bloqueo de **otro** equipo, muestra una advertencia en
Ajustes.

Es un aviso, no un candado: una carpeta sincronizada no permite bloqueo real. Un bloqueo dejado
por un cierre forzado en este mismo computador se detecta como obsoleto (el proceso ya no existe)
y se ignora, para que un cierre brusco no deje una advertencia permanente.

## Esquema

```sql
accounts(
    id TEXT PK, name, kind CHECK (kind IN ('debit','credit')),
    balance INT, credit_limit INT, institution DEFAULT '', created_at, deleted_at)

categories(
    id TEXT PK, name, kind CHECK (kind IN ('expense','income','both')) DEFAULT 'expense',
    color DEFAULT 'slate', sort_order INT, created_at, deleted_at)

import_batches(
    id TEXT PK, source, account_id → accounts NULL, filename DEFAULT '',
    statement_end_date, statement_balance INT, total_rows INT,
    imported_count INT, skipped_count INT, created_at)

rules(
    id TEXT PK, name, priority INT DEFAULT 100, enabled INT DEFAULT 1,
    match_field DEFAULT 'raw_description',
    match_type CHECK (match_type IN ('contains','starts_with','exact','regex')),
    match_value, account_id → accounts NULL,
    kind_filter CHECK (kind_filter IN ('expense','income')),
    set_description, set_category_id → categories NULL,
    set_transfer_account_id → accounts NULL, auto_confirm INT DEFAULT 0, created_at)

movements(
    id TEXT PK, kind CHECK (kind IN ('expense','income')),
    amount INT CHECK (amount > 0), description,
    raw_description DEFAULT '',
    account_id → accounts, date,
    category_id → categories NULL,
    notes DEFAULT '',
    review_status CHECK (review_status IN ('to_review','confirmed')) DEFAULT 'confirmed',
    pending INT DEFAULT 1,
    reconciliation_id → reconciliations NULL,
    import_batch_id → import_batches NULL,
    import_hash,
    to_claim INT DEFAULT 0, claim_id → claims NULL,
    created_at, deleted_at)

claims(
    id TEXT PK, name DEFAULT '', total INT, movement_count INT,
    date, created_at, deleted_at)

transfers(
    id TEXT PK, from_account → accounts, to_account → accounts,
    amount INT CHECK (amount > 0), description DEFAULT '',
    notes DEFAULT '', review_status DEFAULT 'confirmed',
    import_batch_id → import_batches NULL, import_hash,
    secondary_import_hash, linked INT DEFAULT 0,
    date, created_at, deleted_at)

recurring_marks(
    key TEXT PK, status CHECK IN ('confirmed','dismissed'),
    label, created_at)

reconciliations(
    id TEXT PK, net_amount INT, movement_count INT, date, created_at,
    account_id → accounts NULL, statement_balance INT NULL,
    calculated_balance INT NULL, difference INT NULL, notes DEFAULT '')

debts(
    id TEXT PK, person, amount INT CHECK (amount > 0), note DEFAULT '',
    date, paid_at NULL, created_at, deleted_at)

meta(key TEXT PK, value TEXT)
```

### Cómo se leen los saldos

En una cuenta de saldo (`debit`), `balance` es lo que tienes. En una tarjeta (`credit`), `balance`
es lo que **debes**, y `credit_limit` es el máximo. Por eso el signo se invierte: un gasto con la
tarjeta sube `balance`, y pagarla lo baja. La API expone además un campo calculado `available`,
que es el saldo en una y el cupo restante en la otra.

### Categorías

Son planas y opcionales: un movimiento puede no tener ninguna. `kind` dice para qué movimientos se
ofrece (gastos, ingresos o ambos), pero solo ordena las opciones: no impide archivar un ingreso
bajo una categoría de gastos. Los colores son doce tonos de la paleta (`--cat-*`) que evitan
verde y rojo. **Archivar** marca `deleted_at` y deja la categoría puesta en los movimientos
que ya la tenían, así un mes pasado se ve igual; solo deja de ofrecerse para movimientos nuevos.
Un archivo nuevo trae un conjunto inicial sobrio; uno existente que pasa a la versión 5 **no**
recibe categorías (se pueden agregar desde el servidor con `POST /api/categories/defaults`, que no
hace nada si ya hay alguna).

### Por revisar y confirmado

`review_status` dice si alguien ya miró un movimiento o traspaso. `raw_description` guarda el texto
tal como llegó (una línea de cartola, más adelante) y no cambia al editar `description`.

Mientras la conciliación 1.x siga viva, `movements.pending` y `review_status` son **la misma
marca**: pendiente es `to_review` y no pendiente es `confirmed`. Cada escritura actualiza las dos,
y si llegan ambas, manda `review_status`. Los traspasos solo tienen `review_status`. La conciliación
por cuenta (Fase 3) sigue sellando las dos; `pending` queda como espejo y podrá retirarse en una
versión futura.

### Conciliaciones

Una conciliación nueva cierra **una cuenta** a una fecha de corte: guarda el saldo que dijo el banco
(`statement_balance`; en una tarjeta, el cupo utilizado, o sea lo que se debe), el que calculó Sigma
a esa fecha (`calculated_balance`) y `difference = statement_balance - calculated_balance`. Los
movimientos de la cuenta hasta el corte quedan con su `reconciliation_id`. Si se pidió un ajuste, es
un movimiento normal con descripción «Ajuste de conciliación», sellado en el mismo cierre. Ver
[0008](decisiones/0008-conciliacion-por-cuenta.md).

El saldo de una cuenta *a una fecha* no se guarda: se reconstruye restando del saldo actual lo que
movimientos y traspasos hicieron después. Los reportes de patrimonio mes a mes usan la misma
aritmética.

### Rendiciones

`to_claim = 1` es un movimiento marcado «por rendir». Al rendir, todos los marcados pasan a
`to_claim = 0` con el `claim_id` de la rendición nueva, cuyo `total` es gastos menos ingresos. Deshacer
una rendición la marca con `deleted_at` y revierte ese paso. Nada de esto toca saldos,
`review_status` ni `reconciliation_id`. Las que vienen de antes de 1.0 tienen `movement_count = 0`:
solo guardaron el total, y por eso no se pueden deshacer. Ver [0012](decisiones/0012-rendiciones.md).

### Me deben

`debts` es un recordatorio de lo que otras personas deben. No tiene vínculo con ninguna otra tabla ni
aparece en `/api/summary`, y nada la lee fuera de su pantalla y de la insignia de la barra lateral.
`paid_at` vacío es pendiente; con fecha, pagada ese día. Ver [0013](decisiones/0013-me-deben.md).

### Fechas

`date` es el día del movimiento, en formato `YYYY-MM-DD`; es lo que ordena y filtra la interfaz.
`created_at` es cuándo se registró, y sirve solo para desempatar dentro de un mismo día.

### La descripción de un traspaso

`transfers.description` guarda solo la nota que escribió la persona, sin la palabra
"Transferencia". Esa palabra la pone la interfaz al mostrar la fila, y la búsqueda la considera
igual, así que buscar *transferencia* encuentra todos los traspasos y buscar *tarjeta* encuentra
el que dice "pago tarjeta".

## Versiones del formato

La tabla `meta` guarda `schema_version`. Al abrir un archivo, Sigma aplica las actualizaciones
pendientes que hay en `UPGRADES`, dentro de `sigma/db/schema.py`, y siempre después de respaldar.
Un archivo escrito por una versión **más nueva** de Sigma se rechaza en vez de abrirse, porque
abrirlo con código antiguo perdería lo que esa versión agregó.

| Versión | Qué cambió |
|---|---|
| 1 | El formato con el que salió Sigma 1.0.0 |
| 2 | `transfers.description` |
| 3 | Cuentas de inversión (Sigma 1.3.0). Un archivo que no pasó por 1.3.0 se salta este paso |
| 4 | Se retiran las inversiones: se borran sus tablas, y cada cuenta `investment` pasa a `debit` (archivada si su saldo en pesos es 0). Ver [0006](decisiones/0006-retirar-inversiones.md) |
| 5 | Sigma 2.0: tabla `categories`; `movements.category_id`, `raw_description`, `notes` y `review_status`; `transfers.notes` y `review_status`. Lo que estaba pendiente pasa a «por revisar» y no se inventan categorías. El paso es idempotente (revisa si cada columna ya existe) |
| 6 | Sigma 2.0 Fase 2: tablas `import_batches` y `rules`; `import_batch_id` e `import_hash` (con índice único parcial sobre filas activas) en `movements` y `transfers`; `accounts.institution` para autodetectar cuentas al importar |
| 7 | Sigma 2.0 Fase 3: `reconciliations.account_id`, `statement_balance`, `calculated_balance`, `difference` y `notes`, todas opcionales para no tocar las conciliaciones 1.x; índices sobre `reconciliations(account_id, date)` y `movements(reconciliation_id)`. Idempotente |
| 8 | Sigma 2.0 Fase 4: `transfers.secondary_import_hash` (índice único parcial) y `transfers.linked`; tabla `recurring_marks`. Idempotente |
| 9 | Rendiciones: tabla `claims`; `movements.to_claim` y `claim_id`. No marca ningún movimiento existente. Idempotente |
| 10 | Las conciliaciones globales de 1.x (`account_id` vacío) se mueven a `claims` con su mismo `id`; sus movimientos cambian `reconciliation_id` por `claim_id`. Idempotente |
| 11 | Me deben: tabla `debts`, vacía. No toca ninguna fila existente. Idempotente |

Los pasos 5 a 11 son idempotentes: revisan qué existe antes de crearlo o moverlo.

### Traspasos vinculados

Un traspaso con `linked = 1` nació de juntar dos movimientos sueltos de cuentas distintas (el
gasto en una y el ingreso en la otra), no de registrarlo como traspaso. Conserva **los dos hashes
de importación**: `import_hash` el del lado que sale y `secondary_import_hash` el del lado que
entra, ambos con índice único parcial. Así, volver a importar cualquiera de las dos cartolas
reconoce la fila como ya importada. Al separarlo se recrean los dos movimientos, por revisar y
con sus hashes. Los traspasos vinculados tienen `import_batch_id` vacío: «Deshacer importación»
no los toca.

## Migración desde la versión anterior

Si existe una base de la versión pre-1.0 en `~/.local/share/sgm/sigma.db`, la pantalla de
bienvenida ofrece traerla. **El archivo original nunca se toca**: se crea uno nuevo donde tú
elijas y se copian los datos.

Qué cambia en el camino:

| Antes | Ahora |
|---|---|
| `accounts.type` | `accounts.kind` |
| tabla `movement_marks` | columna `movements.pending` |
| `movements.created_at` (era la fecha) | `movements.date` |
| `render_history` | `claims` |
| cuenta reservada `deleted` | cuenta normal marcada como eliminada |
| `~/.config/sgm/config.toml` | tabla `meta` del propio `.db` |

Lo único que no sobrevive es el vínculo entre las rendiciones antiguas y sus movimientos: la
tabla `render_history` guardaba solo un total, sin registrar qué cerraba. Esos movimientos quedan
como ya revisados pero sin rendición asociada. De ahora en adelante el vínculo sí se guarda.

La migración está cubierta por `tests/test_schema.py`, que arma una base con el formato antiguo y
verifica saldos, marcas, fechas y borrados.
