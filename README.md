# Sigma

Registro simple de finanzas personales para macOS y Windows.

Sigma es una aplicación de escritorio para anotar en qué se te va la plata, sin cuentas, sin
suscripción y sin conexión a internet. Todos tus datos viven en un solo archivo que tú eliges: si
lo guardas en tu carpeta de Google Drive, queda respaldado solo.

## Instalación

### macOS (Apple Silicon, M1 o posterior)

1. Descarga `Sigma-AppleSilicon.app.zip` desde
   [Releases](https://github.com/fzunigam/sigma/releases).
2. Descomprime con doble clic y arrastra **Sigma** a tu carpeta `Aplicaciones`.
3. Ábrela. La primera vez macOS la bloquea; abajo está cómo pasar ese aviso.

### Windows (10/11, 64 bits)

1. Descarga `Sigma-Setup.exe` desde
   [Releases](https://github.com/fzunigam/sigma/releases) y ábrelo para instalar Sigma (crea
   acceso directo en el Escritorio y Menú Inicio, y aparece en Aplicaciones de Windows).
2. Si aparece Windows Defender SmartScreen, pulsa **Más información** y luego
   **Ejecutar de todas formas** (solo hace falta la primera vez).

*(También se publica `Sigma-Windows-x64.zip` por si prefieres usarla sin instalar.)*

### La primera vez macOS la bloquea

Sigma no está firmada con una cuenta de desarrollador de Apple, así que el sistema avisa que no
puede comprobar quién la hizo. Para abrirla igual:

1. Haz doble clic en **Sigma** y cierra el aviso que aparece.
2. Abre el menú Apple → **Ajustes del Sistema** → **Privacidad y seguridad**.
3. Baja hasta el mensaje sobre Sigma y pulsa **Abrir de todos modos**.

Solo hace falta una vez. Desde entonces se abre con doble clic como cualquier otra aplicación.

El atajo antiguo de clic derecho → *Abrir* ya no sirve: Apple lo quitó en macOS Sequoia.

Si en vez de eso dice que la app **está dañada**, se perdió algo al descomprimir —normalmente
porque el archivo pasó por otra herramienta o se reenvió por mensajería—. Descárgalo de nuevo
desde Releases y descomprímelo con doble clic en Finder. Si aun así insiste, quita la marca de
cuarentena desde la Terminal:

```bash
xattr -dr com.apple.quarantine /Applications/Sigma.app
```

## Actualizar

Cuando hay una versión nueva, Sigma lo dice abajo en la barra lateral: *"Versión 1.2.0
disponible"*. Haz clic ahí y confirma: Sigma la descarga, la instala y se abre sola en la versión
nueva. No hay que descomprimir ni arrastrar nada, y tampoco vuelve a aparecer el aviso de macOS
—ese permiso solo lo pide lo que se descarga con el navegador—.

Es la única vez que Sigma usa internet. Sin conexión el aviso no aparece y todo lo demás funciona
igual.

**Tus datos no se tocan.** La base de datos vive donde tú la pusiste y los ajustes (qué archivo
abrir, el tema) están fuera de la aplicación, así que reemplazarla no los borra. Si la versión
nueva necesita cambiar el formato del archivo, Sigma hace un respaldo antes de hacerlo y lo
actualiza solo al abrirlo.

### Si prefieres hacerlo a mano

También sirve el camino de siempre, y es el que hay que usar si Sigma avisa que no tiene permiso
para reemplazarse —pasa cuando la aplicación se instaló con `sudo` y pertenece a otro usuario—:

1. Cierra Sigma.
2. Descarga `Sigma-AppleSilicon.app.zip` de la nueva versión y descomprímelo.
3. Arrástralo a `Aplicaciones` y acepta reemplazar la versión anterior.
4. Ábrela. macOS puede volver a pedir el paso de **Abrir de todos modos**: lo que se descarga con
   el navegador trae su propia marca de cuarentena y el permiso no se hereda.

## Primer uso

Al abrirla por primera vez eliges dónde vivirán tus datos:

- **Crear una base de datos nueva** — empezar de cero. Guárdala dentro de tu carpeta de Google
  Drive o Dropbox y el respaldo queda resuelto.
- **Abrir una base existente** — si ya tienes un archivo, por ejemplo en otro computador.
- **Traer datos de la versión anterior** — aparece solo si tenías Sigma instalado antes. Copia tus
  cuentas y movimientos al archivo nuevo sin tocar el original.

Después, crea tus cuentas en **Cuentas** y ya puedes registrar.

## Cómo se usa

**Registrar** está siempre a mano: `+ Nuevo` o `⌘N` (`Ctrl+N` en Windows). Escribes el monto, una descripción y listo.
La cuenta, la fecha y el resto vienen con valores por defecto.

**Resumen** es lo primero que ves: tu patrimonio, lo disponible, la deuda de tarjetas, cómo va el
mes, adónde se fue la plata y qué falta revisar o conciliar. **Reportes** muestra lo mismo con más
detalle y por período, y exporta tus movimientos a CSV para Excel o Numbers.

**Cuentas** pueden ser de dos tipos:

- *De saldo* — una cuenta corriente o el efectivo que llevas encima. Muestra cuánto tienes.
- *Tarjeta de crédito* — tiene un cupo. Muestra cuánto has gastado y cuánto te queda disponible.

**Traspasos** mueven plata entre tus propias cuentas —sacar del banco, pagar la tarjeta— y no
cuentan como gasto ni como ingreso. Puedes agregarles una descripción para distinguirlos.

**Conciliar** es para cuadrar una cuenta con tu banco a fin de mes. En *Cuentas* eliges *Conciliar*,
escribes el saldo real que dice el banco (si importaste una cartola, ya viene puesto) y Sigma te
muestra la diferencia con lo que ella calculó. Confirmas ahí mismo los movimientos que faltaban por
revisar y cierras. Si queda una diferencia, puedes registrar un ajuste. Cada cierre queda en el
historial y siempre puedes abrirlo para ver qué movimientos selló.

**Rendiciones** es para la plata que pagaste tú y otro te tiene que devolver. Marcas *Por rendir* en
los gastos que correspondan (y en los ingresos, si te dieron un anticipo: se descuentan), y en
*Rendiciones* ves cuánto pedir. *Rendir* los cierra juntos y deja la lista lista para empezar de
nuevo. Cada una se puede abrir y exportar a PDF para enviarla. Marcar o rendir no cambia tus saldos. No es lo mismo que conciliar, que compara una cuenta con
el banco.

**Me deben** es para acordarte de quién te debe plata. Anotas la persona, el monto y, si quieres, por
qué; cuando te paga, *Ya me pagó*. Es solo un registro: no toca tus saldos, movimientos ni reportes. Si
la plata vuelve a una de tus cuentas, regístrala como cualquier ingreso.

**Movimientos** muestra un mes a la vez, con sus totales de ingresos, gastos y balance. El
buscador de arriba mira en todo tu historial, no solo en el mes que tienes a la vista, y no
distingue mayúsculas ni tildes.

**Corregir** lo que registraste: el lápiz al final de cada fila abre el movimiento para cambiarle
el monto, la descripción, la cuenta o la fecha. Los saldos se ajustan solos. Eliminarlo también se
hace desde ahí.

## Respaldos

Sigma guarda una copia con la fecha en una carpeta `.sigma-backups/` junto a tu archivo: una vez
al día al abrir la aplicación, y siempre que cambies de base o restaures. Se conservan las últimas
10 y se restauran desde **Ajustes**.

Si además tienes el archivo en Drive o Dropbox, cuentas con el historial de versiones de ese
servicio.

> Una advertencia: no dejes Sigma abierto en dos computadores al mismo tiempo sobre el mismo
> archivo. Sigma te avisa si lo detecta, pero la sincronización puede perder cambios.

## Desarrollo

```bash
make install   # dependencias
make dev       # abrir la aplicación
make check     # lint, tests y build web
make app       # construir dist/Sigma.app
```

Los detalles están en [docs/](docs/): [arquitectura](docs/arquitectura.md),
[base de datos](docs/base-de-datos.md), [interfaz](docs/interfaz.md) y
[desarrollo](docs/desarrollo.md).

## Licencia

[MIT](LICENSE).
