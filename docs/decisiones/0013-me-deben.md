# 0013 — «Me deben» es un registro suelto

**Estado:** aceptada · 2026-12-26

## Contexto

Hace falta un lugar para acordarse de quién debe plata. Se parece a dos cosas que ya existen: las
rendiciones ([0012](0012-rendiciones.md)), que suman movimientos para pedir su devolución, y las
cuentas, que tienen saldo.

## Decisión

- Una tabla propia, `debts`, con persona, monto, motivo y fecha. **No se vincula con nada**: anotar,
  pagar o eliminar una deuda no cambia saldos, patrimonio, movimientos, rendiciones ni reportes.
- «Ya me pagó» solo guarda la fecha. No crea un ingreso ni lo ofrece: si la plata vuelve a una cuenta,
  se registra o se importa como cualquier movimiento, y así nunca se cuenta dos veces.
- La persona es texto, no una entidad con ficha. La pantalla junta los nombres iguales sin distinguir
  mayúsculas ni tildes.
- No hay abonos parciales: si alguien paga una parte, se corrige el monto.

## Consecuencias

- `SCHEMA_VERSION` sube a 11. Es aditivo, pero una versión anterior de Sigma ya no abre el archivo.
