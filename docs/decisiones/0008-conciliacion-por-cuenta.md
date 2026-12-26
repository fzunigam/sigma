# 0008 — La conciliación cierra una cuenta contra el saldo del banco

**Estado:** aceptada · 2026-12-17 · reemplaza el modelo de [0003](0003-conciliacion.md)

## Contexto

La conciliación de 1.x era un lote global y ciego: sumaba todos los movimientos marcados de todas
las cuentas, guardaba el neto y los desmarcaba. Nunca preguntaba la única cosa que importa al
cuadrar: *¿el saldo que dice el banco es el que calcula Sigma?* Una conciliación podía quedar
"hecha" con la cuenta descuadrada y nadie se enteraba.

Con la importación de cartolas (Fase 2) ya existe el dato que faltaba: cada cartola trae su saldo
final (o el cupo utilizado, en una tarjeta).

## Decisión

Una conciliación es un **cierre de fin de mes de una sola cuenta**:

1. Se elige la cuenta y una fecha de corte (hoy, o la de la última cartola importada).
2. Sigma calcula el saldo de esa cuenta *a esa fecha* (`calculated_balance`) deshaciendo lo que
   pasó después del corte, y la persona escribe el que dice el banco (`statement_balance`). Si la
   última cartola importada de la cuenta traía saldo, viene prellenado.
3. La diferencia `statement_balance - calculated_balance` se muestra en vivo y se guarda
   (`difference`).
4. En una **tarjeta** se compara deuda con deuda: el banco informa el cupo utilizado y Sigma guarda
   la deuda en `balance`, así que no hay que invertir ningún signo.
5. Los movimientos por revisar de la cuenta se confirman ahí mismo (`↵`) antes de cerrar.
6. Si queda una diferencia conocida, se puede **registrar un ajuste**: un movimiento
   «Ajuste de conciliación», fechado en el corte, del tipo que lleve el saldo al del banco. Se
   crea dentro de la misma transacción del cierre, así que o pasa todo o no pasa nada.
7. Cerrar sella los movimientos de la cuenta hasta el corte (`pending = 0`,
   `review_status = 'confirmed'`, `reconciliation_id`), y confirma los traspasos por revisar que
   tocan la cuenta.

Cerrar con una diferencia sin ajustar **está permitido**: a veces se sabe que falta un movimiento
y se prefiere buscarlo. La diferencia queda anotada en el cierre y se ve en el historial.

En los datos (`SCHEMA_VERSION` 7): `reconciliations` suma `account_id`, `statement_balance`,
`calculated_balance`, `difference` y `notes`. Las conciliaciones de 1.x quedan intactas, con esas
columnas vacías (desde la versión 10 del esquema son rendiciones, ver [0012](0012-rendiciones.md)).

## Consecuencias

- Se retira la conciliación global: `POST /api/reconciliations` exige cuenta y saldo del banco.
  `movements.pending` sigue existiendo como espejo de `review_status`, pero ya nada lo usa de forma
  propia.
- El ajuste cuenta como ingreso o gasto en los reportes: si el banco tiene menos plata de la que
  Sigma creía, en algún lugar se gastó, y esconderlo maquillaría la tasa de ahorro.
- Los traspasos no guardan `reconciliation_id`, así que el detalle de un cierre lista solo
  movimientos. Si hiciera falta, es una columna más en una versión futura.
- El saldo «a una fecha» se reconstruye desde el saldo actual. Es exacto mientras los saldos se
  mantengan al escribir (invariante 1 de `arquitectura.md`); el saldo inicial de una cuenta cuenta
  como anterior a todo movimiento.
