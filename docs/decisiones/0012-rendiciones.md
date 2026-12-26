# 0012 — Las rendiciones vuelven, separadas de la conciliación

**Estado:** aceptada · 2026-12-26 · recupera la mecánica que [0003](0003-conciliacion.md) renombró
y [0008](0008-conciliacion-por-cuenta.md) reemplazó

## Contexto

El ciclo `render` de las versiones 0.x servía para **rendir**: marcar los gastos e ingresos que
otro tiene que devolver, sumarlos y cerrarlos en grupo para pedir la plata. La 1.0 leyó ese nombre
como «cuadrar» y lo llamó conciliación; la 2.0 convirtió la conciliación en el cierre de una cuenta
contra el saldo del banco, que es lo que la palabra significa, y la marca pasó a ser «por revisar».
Con eso la rendición desapareció.

Son tres preguntas distintas:

| | Pregunta | Alcance |
|---|---|---|
| Por revisar | ¿Ya miré este movimiento? | Un movimiento |
| Conciliar | ¿El saldo de Sigma es el del banco? | Una cuenta, a una fecha |
| Rendir | ¿Cuánto me tienen que devolver? | Los movimientos que marques, de cualquier cuenta |

## Decisión

- Una marca propia, **Por rendir** (`movements.to_claim`), que se pone a mano y nace apagada. No
  cambia saldos, ni el estado de revisión, ni los reportes.
- **Rendir** cierra todo lo marcado en una rendición (`claims`) con su total, y cada movimiento
  recuerda en cuál quedó (`movements.claim_id`). Un movimiento está a lo más en una.
- El total es **gastos menos ingresos**: un ingreso marcado es plata que ya te adelantaron.
- Una rendición es una foto, igual que una conciliación: no cambia si después se corrige o elimina
  un movimiento. **Deshacer** la elimina y devuelve sus movimientos a «por rendir».
- Un movimiento por rendir o rendido no se convierte en traspaso: ni las sugerencias, ni una
  importación, ni una regla lo tocan, porque se perdería de la rendición.

## Consecuencias

- `SCHEMA_VERSION` sube a 9. Al actualizar no se marca nada: lo que en 1.x estaba marcado ya se
  mezcló con «por revisar» en la versión 5 y no hay cómo distinguirlo.
- Las conciliaciones globales de 1.x siguen en el historial de Conciliar. Pudieron usarse para
  rendir o para cuadrar, y Sigma no puede saber cuál.
- No se registra si la devolución llegó. Si hiciera falta, es un estado más en `claims`.
