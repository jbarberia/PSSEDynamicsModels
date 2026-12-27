# Editor de modelos dinámicos para PSSE

Se dibuja el diagrama de bloques, al estilo de PSCAD, y el editor genera el Fortran y el registro `.dyr` para **PSSE 34 y 36**, compila la DLL y la prueba.

![Diagrama](docs/img/diagrama.png)

## Arrancar

```
py -3.14 main.py ejemplos/MISEXS.json
```

Hace falta Python 3.14 con PyQt5. Para compilar y probar: PSSE 36.6, `pssetools` y el compilador Intel de siempre; para las corridas en PSSE 34, además,
`C:\Python27\python.exe` (se cambia con la variable `PSSE34_PYTHON`).

## Uso

| Qué | Cómo |
|---|---|
| Traer un bloque | En **Master**, seleccionar y Ctrl+C; en el modelo, Ctrl+V. También arrastrándolo hasta la pestaña del modelo, o con clic derecho > Insertar |
| Cable | **Ctrl+W**. Cada clic pone un vértice; termina al tocar un puerto u otro cable, o con clic derecho. Mayús dobla primero en vertical. Esc cancela |
| Conexión | Por contacto. Dos cables que sólo se cruzan no se unen; la unión se marca con un punto |
| Parámetros | Doble clic. Se escribe un número, el nombre de un CON (`KA`) o una cuenta (`1/TB`). "Pasar a CON" crea la fila en la planilla |
| Tabla por puntos | Doble clic y cargar X e Y; pega desde Excel. "Pasar a CON" crea un CON por cada valor |
| Saturación | SE(E) por dos puntos: cuadrática (la del IEEET1 de PSSE), exponencial o potencia. La salida es E·SE(E) o SE(E) |
| CON e ICON | Pestaña de abajo. La fila es la posición (J, J+1…). Copia y pega con Excel; al pegar filas completas se reconocen por el nombre |
| VAR | Apoyar un **Scope** sobre un cable. El orden y la descripción se cambian en "VAR y STATE" |
| Grupos | Ctrl+G agrupa y Ctrl+Mayús+G desagrupa. Alt+clic elige un solo elemento |
| Bloque propio | Elegir los componentes y **Ctrl+B**: quedan en un bloque con entradas, salidas y parámetros. Clic derecho > "Abrir el bloque" lo muestra en su pestaña; lo que se cambia ahí vale para todas las copias del modelo |
| Reutilizarlo | Clic derecho > "Guardar en Master": aparece en "Mis bloques" para cualquier modelo. También se copia y pega entre modelos. Cada copia lleva sus propios valores |
| Código a mano | Bloque **Fortran del usuario**, en Master > Propios (ver abajo) |
| Girar y espejar | Ctrl+R y Ctrl+M |
| Vista | Ctrl+rueda acerca, botón central desplaza, Ctrl+0 muestra todo |

Los errores salen abajo; con un clic se va al bloque.

## Fortran del usuario

El bloque tiene las entradas, salidas y memorias (cada una es una VAR) que se le pongan, y estas partes, todas opcionales:

| Parte | Cuándo corre |
|---|---|
| Cálculo | MODE 2 y MODE 3. Da las salidas |
| Inicio | MODE 1. Valor inicial de las memorias |
| Una vez por paso | Donde se elija: MODE 2, MODE 3 o T-ENTRY. Cambia las memorias y puede maniobrar |
| Inversa | MODE 1. Da las entradas a partir de la salida, para inicializar hacia atrás |
| Subrutinas y funciones | Cuando se las llame desde las otras partes |

Se usan por su nombre las entradas, salidas, memorias, CON e ICON, y `TIEMPO`, `DT`, `BARRA` y `MAQUINA`. `CALL AVISA('texto')` escribe en el registro de PSSE.

En "Una vez por paso" se pueden pegar las líneas de un `.py` o `.idv`: `BAT_DIST_MACHINE_TRIP`, `BAT_DIST_BRANCH_TRIP` y `BAT_DIST_BUS_TRIP` (o `psspy.dist_…`), también
detrás de un `IF (…)`. Se traducen a las rutinas de PSSE que funcionan desde un modelo, porque las `DIST_…_API` no sirven ahí: en 36 no hacen nada y en 34 sólo actúan en MODE 2.

**Dónde actúa** (el diagrama lo muestra debajo del bloque):

- **MODE 3:** con las salidas, antes de resolver la red. Es lo normal en un regulador o gobernador.
- **T-ENTRY:** apenas resuelta la red, una vez por paso. Es donde actúan los relés; hay que elegir la clase **Relé o protección de máquina** (IC 505, IT 2),
  la única de máquina en la que PSSE lo admite. El nombre del modelo no puede empezar con T.
- **MODE 2:** con las derivadas, después de resolver la red. No admite maniobras.

`ejemplos/RELE59.json` es un relé de sobretensión con temporizado.

![Relé](docs/img/rele.png)

## Pruebas del modelo

La pestaña **Pruebas** compila el modelo y lo corre en PSSE sobre una máquina con línea y barra infinita: escalón de VREF o GREF, escalón en vacío (ESTR), carga en
máquina aislada (GSTR), falla y régimen permanente. Muestra las curvas, el sobrepico y los tiempos. Se puede correr en las dos versiones, superponer la corrida
anterior y comparar con otro modelo pegando su registro `.dyr`.

**Perturbar señal, VAR o CON** suma un escalón, una rampa, un pulso o una senoidal a cualquier señal del diagrama desde t = 1 s, o un escalón a un CON o a una VAR que el modelo
recuerde. Con **Modelo solo**, las entradas quedan congeladas en su valor inicial, la salida no va a la máquina y las maniobras sólo se avisan: se ve la respuesta
del modelo sin que la red intervenga. Usa una versión de ensayo del modelo, aparte del código que se exporta.

![Pruebas](docs/img/pruebas.png)

## Cómo se genera el código

- Los bloques dinámicos usan las funciones oficiales de PSSE (`ELEMBLOCKS`), con límites sin windup.
- **Inicialización:** parte de EFD o PMECH y de las señales medidas, y despeja hacia atrás hasta VREF, GREF o una referencia propia. Si algo no se puede despejar, o
  sobra una condición, lo avisa.
- **Lazos:** se cortan en un integrador o un primer orden. Un lazo sin ninguno de los dos es un error y se muestra el camino.
- **Tabla y saturación:** al inicializar se invierten si hace falta. Si la tabla repite un valor, toma el X del primer tramo y lo avisa.
- Los valores van sólo al `.dyr`; el código usa la posición en CON.
- PSSE 34 sólo admite descripciones de CON e ICON; en 36 se escriben también las de STATE y VAR.

## Límites actuales

- Modelos de máquina: excitación, gobernador, estabilizador, limitadores y relés. No hay modelos de red, eólicos, HVDC ni misceláneos.
- No hay lectura de otra barra. Un bloque guardado en Master se copia al modelo: si después cambia en Master, los modelos que ya lo usan no se enteran.
- El caso de prueba tiene una sola máquina: sirve para verificar el modelo, no reemplaza la prueba en la red real.

## Para quien toque el código

`app/nucleo` (documento, redes, expresiones), `app/catalogo` (bloques y señales), `app/fortran` (generador), `app/ensayo` (corridas en PSSE), `app/interfaz`.

```
py -3.14 -m pytest -q pruebas -m "not psse"   todo lo que no necesita PSSE (30 s): núcleo, código, interfaz y panel
py -3.14 -m pytest -q pruebas -m psse         cuatro pruebas del panel con PSSE de verdad (2 min)
py -3.14 pruebas/psse/validar.py       contra SEXS, TGOV1 e IEEET1 (con y sin saturación), en 34 y 36
py -3.14 pruebas/psse/propios.py       maniobras del Fortran del usuario contra las externas, y versión de ensayo
py -3.14 pruebas/psse/funciones.py     funciones de transferencia contra cuentas propias (después de validar.py)
py -3.14 pruebas/psse/curvas.py        tabla y saturación en todo su rango, con sus inversas (no usa PSSE)
```
