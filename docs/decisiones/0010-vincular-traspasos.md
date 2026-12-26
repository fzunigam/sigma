# 0010 — Vincular las dos mitades de un traspaso

**Estado:** aceptada · 2026-12-17

## Contexto

Al importar la cartola de la cuenta corriente y la de la CuentaRUT, un mismo traspaso aparece dos
veces: como gasto en una y como ingreso en la otra. Lo mismo con el pago de una tarjeta. Sin
cuidado, el Resumen cuenta ese dinero como gasto *y* como ingreso, y los reportes se inflan.

## Decisión

Un traspaso entre cuentas es **un** registro (`transfers`). Cuando Sigma ve dos movimientos que
parecen sus dos mitades, ofrece juntarlos:

- **Qué cuenta como pareja:** cuentas distintas, mismo monto exacto, uno sale y otro entra, hasta
  3 días de diferencia. Si alguna descripción trae una pista («TEF», «TRASPASO», «MONTO
  CANCELADO», «PAGO TARJETA»), la coincidencia es *alta*; sin pista es *posible*.
- **Qué se hace:** nunca solo. En Movimientos aparece un aviso con «Vincular como 1 traspaso
  (A → B)». En Importar es una opción de la fila, marcada de antemano únicamente cuando la
  coincidencia es alta; una coincidencia posible se importa normal salvo que la persona elija
  vincular.
- **Cómo queda:** un traspaso confirmado con `linked = 1`. Conserva **los dos hashes de
  importación** (`import_hash` y `secondary_import_hash`), así que volver a importar cualquiera
  de las dos cartolas lo reconoce como duplicado. Los saldos no cambian: dos movimientos que
  netean a cero se reemplazan por un traspaso que también lo hace.
- **Una tarjeta no puede ser origen** de un traspaso. El pago de tarjeta va de una cuenta de saldo
  a la tarjeta.
- **Pagos de tarjeta sin pareja** (2026-12-26): al importar el estado de cuenta se proponen como
  traspaso nuevo desde la cuenta que la persona elija, no como ingreso. Por eso también se comparan
  con los traspasos vinculados que tienen un solo hash: un pago anotado a mano y ya reconocido en la
  cartola de la cuenta se contaría dos veces.
- **Deshacer:** *Separar* recrea los dos movimientos, por revisar y con sus hashes.

## Consecuencias

- Los traspasos vinculados no pertenecen a ninguna importación (`import_batch_id` vacío), por eso
  «Deshacer importación» no los destruye. A cambio, **deshacer una importación no deshace los
  vínculos que se hicieron con sus filas**: hay que usar *Separar*. Se aceptó porque la alternativa,
  borrar un traspaso que además afecta a otra cartola, era peor.
- Si una de las dos filas ya no está disponible al confirmar la importación, la fila se importa
  como un movimiento normal en vez de fallar.
