# 0011 — Gastos recurrentes detectados, no declarados

**Estado:** aceptada · 2026-12-17

## Contexto

Suscripciones, arriendo y cuentas fijas son el compromiso mensual que más cuesta ver mirando
movimientos sueltos. Pedirle a la persona que los declare uno por uno sería trabajo extra, justo lo
que Sigma evita.

## Decisión

`sigma/services/recurring.py` los **detecta** a partir de los gastos confirmados:

- Se agrupan por comercio (la misma clave que usa Reportes).
- Cuenta como recurrente la racha más reciente con **al menos 2 cobros**, separados entre 25 y 35
  días, y con montos dentro de un 10 % del último.
- Está *activo* mientras no pasen más de 10 días de la fecha estimada del siguiente cobro.
- El compromiso mensual es la suma de los últimos montos; la proyección anual, ese total por 12.
- Los ajustes de conciliación nunca cuentan.

La persona solo corrige: «No es recurrente» descarta y «Se repite cada mes» fuerza la inclusión.
Esas marcas son lo único que se guarda (`recurring_marks`); la detección se recalcula al pedirla,
así que siempre refleja el historial actual y no hay nada que sincronizar.

## Por qué en un módulo aparte

`reports.py` ya está cerca del límite de tamaño razonable. Recurrentes comparte su clave de
comercio, pero tiene su propio ciclo (marcas, historial), así que vive en `services/recurring.py`.

## Fuera de alcance

Cobros que no son mensuales (anuales, semanales), alertas por correo o notificaciones, y
presupuestos.
