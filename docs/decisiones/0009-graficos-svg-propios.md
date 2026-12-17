# 0009 — Gráficos en SVG propio, sin librería

**Estado:** aceptada · 2026-12-17

## Contexto

La Fase 3 agrega gráficos: barras de flujo de caja, líneas de tasa de ahorro y patrimonio, un
anillo de categorías y barras de ranking. La opción habitual es `recharts`.

## Decisión

Se dibujan a mano, en SVG, en `web/src/components/charts/` (`FlowChart`, `LineChart`, `Donut`,
`RankBars`, más `scale.ts` con la escala y la medición del ancho). Razones:

- **Tema.** El SVG lee `var(--accent)`, `var(--cat-slate)`, `var(--line)`…: cambiar de tema
  repinta sin código. Con una librería habría que pasar colores calculados y volver a renderizar.
- **Reglas de color.** Los gráficos usan solo grafito, acento y los tonos `--cat-*`; verde y rojo
  quedan para el signo del dinero. Es más fácil garantizarlo cuando cada marca la escribimos
  nosotros.
- **Peso.** El bundle completo pesa ~420 KB; `recharts` con sus dependencias (d3) habría sumado un
  tercio más, para una app que se abre desde disco y empaqueta con PyInstaller.
- **Alcance.** Son cuatro formas simples y fijas. No hay zoom, animación de datos ni ejes
  múltiples que justifiquen una librería.
- **`<Money>`.** Las cifras de los ejes y de los tooltips son HTML sobre el SVG y pasan por
  `Money` (con `compact` para `$1,2M`), así que el formato sigue en un solo lugar.

## Consecuencias

- Hay que mantener ~400 líneas de código de gráficos. Cada uno cabe en un archivo y no depende de
  nada.
- Cada gráfico lleva una tabla `sr-only` o texto equivalente, y las categorías se leen además en
  la tabla del lado: el color nunca es la única forma de saber qué es qué.
- Si algún día hace falta un gráfico que no encaje (mapa de calor, dispersión), se reevalúa.

## CSV

La exportación usa UTF-8 con BOM y **`;` como separador**: un Excel configurado en español pone
una fila con comas entera en la primera columna, y Numbers y Google Sheets detectan ambos. Los
traspasos no se exportan (no son ingreso ni gasto) y los montos van con signo para que la suma de
la columna sea el balance. El texto que empieza con `=`, `+`, `-` o `@` se antepone con `'` para
que una descripción nunca se ejecute como fórmula. Dentro de la ventana el archivo lo guarda
Python con el diálogo nativo (`Bridge.export_movements`), porque WKWebView no descarga archivos.
