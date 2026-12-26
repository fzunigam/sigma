# Interfaz

Este documento describe el sistema de diseño **que el proyecto usa realmente**. Si cambias algo
aquí, cámbialo también en `web/src/styles.css`.

## Principios

**Registrar es lo importante.** Está a un gesto de cualquier pantalla: `+ Nuevo` o `⌘N`. Necesita
dos campos para funcionar: monto y descripción. Todo lo demás tiene un valor por defecto
razonable. Resumen es para leer, no para llenar: no tiene formulario.

**Lenguaje llano.** "Gasto", "Saldo disponible", "Conciliar". Nada de "Verification Node",
"Chronological Activity" ni "Ledger". Si una etiqueta necesita explicación, está mal escrita.

**Verde y rojo son el signo del dinero.** Nunca se usan para botones, estados, validaciones ni
decoración. Un número verde siempre significa que entra plata; uno rojo, que sale. Para llamar la
atención está el acento; para advertir, `--caution`.

**Todo monto pasa por `<Money>`.** Ese componente es el único que decide formato y color. Nunca
formatees un peso a mano en un componente.

**Densidad pareja.** Las filas de listas miden lo mismo en todas las pantallas. Las cifras van
alineadas a la derecha y con `tnum` para que las columnas cuadren.

## Tokens

Definidos en `web/src/styles.css`. Se usan a través de las utilidades de Tailwind
(`bg-surface`, `text-text-muted`, `border-line`…), nunca con valores literales.

Los neutros son **grafito**: un gris con un leve tono azul tinta (tono 268 en OKLCH), el mismo
del ícono de la app. No uses grises puros ni otro tono para fondos, bordes o texto.

| Token | Para qué |
|---|---|
| `--sidebar` / `--canvas` | Barra lateral y fondo de la ventana |
| `--surface` / `--surface-hover` | Tarjetas, panel de la lista y su estado al pasar el cursor |
| `--surface-raised` | El inspector: la capa más cercana |
| `--field` / `--field-line` | Campos de formulario: siempre enmarcados, un poco más hundidos que su panel |
| `--cat-*` | Doce tonos de categoría (grafito, azul, celeste, turquesa, índigo, violeta, magenta, rosado, naranjo, amarillo, café, arena); nunca verde ni rojo |
| `--line` / `--line-strong` | Bordes de un pelo, y su versión de énfasis |
| `--text` / `--text-muted` / `--text-subtle` | Los tres niveles de texto, y son suficientes |
| `--accent` / `--accent-soft` | La única acción destacada por pantalla |
| `--positive` / `--negative` | Exclusivamente el signo del dinero. Los gráficos **no** los usan |
| `--caution` | Advertencias (bloqueo del archivo) y el punto de «por revisar» |
| `--brand-ink-top` / `--brand-ink-bottom` / `--brand-mark` | Solo el logo; iguales en los dos temas |

Las superficies van escalonadas: barra lateral < lienzo < lista < inspector, cada una un paso más
cerca de ti. Los paneles grandes (`--radius-panel`) llevan sombra (`--shadow-panel`). La fila de una
lista mide 46 px.

Hay tema oscuro y claro; el oscuro es el que viene por defecto. El tema se aplica con
`data-theme` en `<html>` y se guarda en los ajustes de la aplicación.

## Tipografía

Fuentes del sistema, a propósito: la aplicación funciona sin conexión dentro de su propia
ventana, así que pedir una fuente web solo puede ser una demora o un error. San Francisco ya trae
cifras tabulares, que es lo único que la app necesita de una tipografía.

Tamaños: 20px para el título de una pantalla, 14px para el cuerpo, 13px para filas de datos, 11px
para etiquetas y notas al pie. No hay más.

## Identidad visual

**El logo** es una Σ dibujada con contraste (diagonales gruesas, barras finas y remates cortos a
la derecha), en color `--brand-mark` sobre un cuadrado redondeado en degradado grafito
(`--brand-ink-top` → `--brand-ink-bottom`). El original es `assets/logo.svg`; de ahí salen
`web/public/logo.png` (`make logo`), el `.icns` (`make app`) y el `.ico` de Windows
(`scripts/windows_icon.py`). El dibujo lleva el margen transparente que pide macOS; en Windows los
íconos llenan su cuadro, así que el `.ico` se recorta al cuadrado grafito. Dentro de la app se dibuja con el
componente `Logo`, nunca con una imagen ni con la letra Σ de una fuente.

| Color | Valor | Uso |
|---|---|---|
| Tinta | `#2D3344` → `#151821` | Fondo del ícono |
| Marca | `#EEF1F6` | La Σ |
| Acento | `--accent` | Interfaz, nunca el logo |

**El nombre** se escribe "Sigma", con la fuente del sistema en seminegrita y espaciado levemente
cerrado (`tracking-tight`). No hay lema, otra fuente ni versión del nombre en mayúsculas.

**Reglas:**

- El logo aparece en cuatro lugares: el ícono de la app, la barra lateral (28 px), la pantalla
  de bienvenida (48 px) y el README. No se agrega como decoración en otras pantallas.
- Siempre sobre su cuadrado grafito, igual en tema claro y oscuro. Sin contornos, sombras extra,
  rotaciones ni otros colores; jamás verde, rojo ni ámbar, que tienen significado en la interfaz.
- Alrededor del logo junto al nombre queda libre al menos la mitad de su alto.
- Si cambia el dibujo, se cambia en `assets/logo.svg` y en `Logo.tsx` a la vez: son el mismo
  trazo.

## Estructura de la ventana

**Barra lateral:** logo, **Saldos** en vivo (un clic filtra Movimientos por esa cuenta; `+` crea una
cuenta; los saldos son texto neutro, nunca verde ni rojo), navegación (Resumen, Movimientos con una
insignia de «por revisar», Cuentas, Reportes, Rendiciones con una insignia de «por rendir», Me deben con una insignia de deudas pendientes, sección Automatización con Importar, Reglas y Recurrentes, y Ajustes) y, al
pie, el nombre del `.db`, la versión y el tema. Navegación: Resumen `⌘1`, Movimientos `⌘2`,
Cuentas `⌘3`, Reportes `⌘4`, Importar `⌘5` (también `⌘I`), Reglas `⌘6`, Recurrentes `⌘7`, Rendiciones `⌘8`, Me deben `⌘9`, Ajustes `⌘,`. La conciliación no tiene entrada propia:
se abre desde Cuentas o desde Resumen y deja *Cuentas* iluminada.

**Barra superior:** el buscador-paleta (`⌘K`) y `+ Nuevo` (`⌘N`). La paleta salta de vista, filtra
Movimientos por cuenta o categoría, busca texto y abre un registro nuevo.

**Registro rápido (`⌘N`):** un diálogo con monto, fecha, descripción, cuenta, categoría opcional y
notas, para Gasto, Ingreso o Traspaso. Lo que se registra ahí queda confirmado.

## Movimientos (maestro-detalle)

Encabezado con mes o rango, pestañas con contador (Todos, Gastos, Ingresos, Traspasos, Por revisar,
Sin categoría), búsqueda y filtros (cuenta, categoría, orden). A la izquierda la lista agrupada por
día con el neto de cada uno; a la derecha el **inspector**, que guarda cada campo al salir de él y
cuyo botón *Confirmar* (`↵`) marca la fila como revisada y pasa a la siguiente pendiente. Al pie,
los atajos y los totales del filtro activo.

| Tecla | Acción |
|---|---|
| `J` / `K` (o flechas) | Moverse por la lista |
| `Espacio` | Marcar o desmarcar la fila (aparece la barra de acciones en lote) |
| `↵` | Confirmar la fila abierta y avanzar |
| `Esc` | Quitar la selección |
| `⌘K` / `⌘N` / `⌘I` | Buscar o ir a, registrar, importar |
| `⌘1`…`⌘9` | Ir a cada pantalla |
| `?` o `⌘/` | Mostrar la lista de atajos |

La lista completa está dentro de la app (menú Ayuda → Atajos de teclado) y en el menú Archivo e Ir.

Escribir en la búsqueda deja de usar el mes y mira todo el historial. Confirmar y categorizar
actualizan la lista antes de que el servidor responda y se deshacen si este lo rechaza.

### Vincular traspasos

Cuando dos movimientos sin confirmar de cuentas distintas parecen ser las dos mitades de un mismo
traspaso (mismo monto exacto, uno que sale y otro que entra, hasta 3 días de diferencia o una
palabra como «TEF» o «MONTO CANCELADO»), Movimientos muestra arriba un aviso sobrio con el botón
**«Vincular como 1 traspaso (A → B)»**. Se puede descartar con «Ahora no». Vincular deja un aviso
con *Deshacer*; en el inspector de un traspaso vinculado, *Separar* lo devuelve a dos movimientos.
En Importar la misma idea aparece como una opción más de la fila, y solo se marca sola cuando la
coincidencia es clara.

Los pagos de una tarjeta («MONTO CANCELADO») que aún no están en Sigma se proponen como traspaso
hacia ella. Un solo selector, sobre la lista, dice desde qué cuenta salieron todos; viene elegida la
del último pago a esa tarjeta o, si no hay, la del mismo banco o la única cuenta de saldo. Si no se
puede saber, queda vacío y los pagos se omiten hasta elegir una.

### Importar: la lista antes de confirmar

Cada fila muestra el **nombre en cartola** y, al lado, un **nombre personalizado** opcional: viene con el
que define la regla que calzó o vacío, y `↵` / `⇧↵` pasan al siguiente o al anterior. Vacío significa que
se usa el de la cartola. La casilla **Rendir** marca el movimiento «por rendir»; el resumen de la lista
dice cuántos van y cuánto suman (gastos menos ingresos). Ambos aparecen solo en lo que se va a importar,
y *Rendir* no aparece en los traspasos. Cambiar la cuenta destino conserva nombres y marcas.

## Resumen

Cuatro tarjetas: **Patrimonio neto**, **Disponible en cuentas**, **Deuda en tarjetas** (con barra
de cupo utilizado) y **Balance del mes** (la única en verde o rojo, porque es un flujo; compara
con el mes anterior). Debajo, el **flujo de caja** de los últimos 6 meses, las **categorías del
mes** (cada barra abre Movimientos con ese mes y esa categoría) y una bandeja **Pendiente** con
los movimientos por revisar, el estado de conciliación de cada cuenta («Conciliada hace 3 días» /
«Sin conciliar este mes», que abre el asistente) y los últimos movimientos.

## Recurrentes

Lista de lo que Sigma detectó que se repite cada mes: arriba el compromiso mensual, la proyección
anual y la cantidad de cobros activos; debajo, cada cobro con su próxima fecha estimada, un enlace
a su historial y una equis para decir «No es recurrente». Los descartados quedan plegados al final
con «Volver a considerar». Desde el inspector de un gasto, «Se repite cada mes» lo marca a mano.
Los montos son neutros: un cobro recurrente es un compromiso, no una ganancia ni una pérdida.

## Primeros pasos

Un archivo sin cuentas muestra, en vez de Resumen, una bienvenida de tres pasos: elegir las
cuentas (Santander Cuenta Corriente, Santander Tarjeta de Crédito, BancoEstado CuentaRUT u otra),
importar una cartola y revisar. Elegir crea las cuentas con su institución, para que Importar las
reconozca sola.

## Reportes

Arriba: período (Este mes, 3 meses, 6 meses, Este año, Todo), cuenta y **Exportar CSV**. Luego, una
franja de observaciones y cuatro bloques: **desglose por categoría** (anillo y tabla con %,
variación frente al período anterior; una fila abre Movimientos con ese rango), **flujo de caja y
tasa de ahorro**, **evolución de patrimonio y deuda** (al cierre de cada mes) y **top comercios**
(variantes de un mismo lugar agrupadas). Las categorías y los comercios siguen el período exacto;
los gráficos por mes necesitan varios meses para mostrar una tendencia, así que «Este mes» y «3
meses» igual dibujan los últimos seis.

Los gráficos están en `web/src/components/charts/`, en SVG propio (ver
[0009](decisiones/0009-graficos-svg-propios.md)). Reglas: solo grafito, acento y los tonos
`--cat-*`; nunca verde ni rojo; cada cifra, por `Money`; y un gráfico nunca es la única fuente de un
número (el color se lee también en la tabla o el tooltip). Desde otra pantalla, Movimientos recibe
rangos de fechas, «sin categoría» o «solo gastos» como *chips* que se quitan con un clic.

## Conciliación

Se abre con **Conciliar** en cada cuenta (Cuentas) o desde la bandeja de Resumen. De izquierda a
derecha: saldo en Sigma a la fecha de corte, **saldo real del banco** (prellenado desde la última
cartola importada) y la **diferencia** en vivo, neutra, con «Cuadra» o el sentido de la diferencia.
En una tarjeta se compara deuda con cupo utilizado. Debajo, la opción de registrar un ajuste y los
movimientos **por revisar** de la cuenta (`↵` confirma y pasa al siguiente, o *Confirmar todos*).
A la derecha, la última conciliación y **Cerrar conciliación**. El historial de cierres (en
Cuentas y en el asistente) abre cada uno para ver qué movimientos selló.

## Rendiciones

A la izquierda, los movimientos marcados **Por rendir** de todas las cuentas y meses; la equis quita la
marca. A la derecha, el **total a pedir** (gastos menos ingresos, neutro: es un total, no un flujo), un
nombre opcional y **Rendir**. Abajo, las rendiciones hechas; cada una abre sus movimientos y ofrece
*Exportar PDF* y *Deshacer rendición*. La marca se pone en el registro rápido, en el inspector o en lote. En las filas
es un recibo: en acento si está por rendir, tenue si ya se rindió.

## Me deben

A la izquierda, lo **pendiente**: una fila por deuda, y si alguien debe más de una, sus filas quedan juntas
bajo su nombre y su total. Un clic en la fila la edita; *Ya me pagó* la pasa a **Ya pagadas**, desde
donde *Aún me debe* la devuelve. A la derecha, cuánto te deben en total y el formulario para anotar. Los
montos son neutros: es un recordatorio, no plata que entró.

## Componentes

`web/src/components/` — `Button`, `Card` + `SectionHeader` + `PageHeader`, `Field` (con `Input`,
`AmountInput`, `Select`, `Checkbox`, `Segmented`), `Modal`, `Money`, `ActivityList`, `EmptyState`,
`Logo`, `Sidebar`, `TopBar`, `CommandPalette`, `CategorySelect`, `CategoryDot`, `ActivityRow`, `Toaster` y
`charts/` (`FlowChart`, `LineChart`, `Donut`, `RankBars`, `Legend`).

Antes de escribir una pieza nueva, revisa si alguna de esas ya sirve. `ActivityRow` es el único
lugar donde se dibuja un movimiento; lo usan `ActivityList` (Resumen), la lista agrupada de
Movimientos, la lista de por revisar de la conciliación y el detalle de un cierre.

## Errores

Un error de un campo se muestra **junto al campo**, no como notificación flotante. Las
notificaciones (`Toaster`) son para confirmar algo que ya pasó o para avisar de una falla que
ocurrió en otra parte de la pantalla.

El texto del error viene del backend y ya está escrito en español para la persona. No lo
reemplaces por uno genérico.

## Accesibilidad

- Cada control tiene `id` y su `<label>` asociado, o un `aria-label`.
- El foco se ve: hay un `:focus-visible` global con el color de acento.
- Los diálogos se cierran con Escape (solo el de más arriba), mantienen el foco dentro mientras
  están abiertos y lo devuelven al control que los abrió.
- Se respeta `prefers-reduced-motion`: sin animaciones, sin desplazamiento suave y con el indicador
  de carga más lento en vez de apagado.

## Movimiento

Tres animaciones, y ninguna dura más de 280 ms: `rise` para el contenido de una pantalla, `fade`
para el fondo de un diálogo, `pop` para el diálogo. Las transiciones de hover son de 150 ms.
