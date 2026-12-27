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
| CON e ICON | Pestaña de abajo. La fila es la posición (J, J+1…). Copia y pega con Excel; al pegar filas completas se reconocen por el nombre. Un ICON lleva un entero o un texto de hasta 12 caracteres; `'1'` entre comillas es un identificador, `1` es un entero |
| VAR | Apoyar un **Scope** sobre un cable. El orden y la descripción se cambian en "VAR y STATE" |
| Grupos | Ctrl+G agrupa y Ctrl+Mayús+G desagrupa. Alt+clic elige un solo elemento |
| Bloque propio | Elegir los componentes y **Ctrl+B**: quedan en un bloque con entradas, salidas y parámetros. Clic derecho > "Abrir el bloque" lo muestra en su pestaña; lo que se cambia ahí vale para todas las copias del modelo |
| Reutilizarlo | Clic derecho > "Guardar en Master": aparece en "Mis bloques" para cualquier modelo. También se copia y pega entre modelos. Cada copia lleva sus propios valores |
| Código a mano | Bloque **Fortran del usuario**, en Master > Propios (ver abajo) |
| Notas | **Ctrl+T** pone una nota donde está el mouse. Doble clic cambia el texto y el color; tirando de la esquina doblada cambia de tamaño. Queda detrás de los bloques y no pasa al código |
| Girar y espejar | Ctrl+R y Ctrl+M |
| Vista | Ctrl+rueda acerca, botón central desplaza, Ctrl+0 muestra todo |

Los errores salen abajo; con un clic se va al bloque.

## Clases de modelos

Están los 51 tipos de modelo de PSSE 34 y 36, salvo los que se llaman desde CONEC y CONET (IC 0 y 8), que en 36 no existen. La clase se elige en **Datos del
modelo**, que pide lo que lleva el registro `.dyr` (barra, extremo, nombre de la línea de cc…). **Archivo > Nuevo modelo de muestra** arma uno chico y completo de
cada clase, para partir de ahí; son diagramas genéricos, no equipos reales.

![Clases](docs/img/clases.png)

| Grupo | Clases (IC) |
|---|---|
| Generación | sistema de excitación (4), turbina y gobernador (5), gobernador de máquina compuesta (11), estabilizador (3), limitador de subexcitación (9), limitador de sobreexcitación (10), compensador de tensión (2), control de carga de turbina (23), generador (1) |
| Eólica y solar | generador o convertidor (101), control eléctrico (102), turbina (mecánico) (103), control de paso (104), aerodinámico (105), ráfaga de viento (106), control auxiliar (107) |
| Carga y motores | característica de carga (12), máquina de inducción (25) |
| Compensación y corriente continua | shunt controlado (SVC) (24), FACTS en derivación (STATCOM) (21), línea de cc de dos terminales (18), línea de cc multiterminal (19), línea de cc VSC (20), señal auxiliar de cc o FACTS (17) |
| Protecciones | relé de línea (14), relé de carga (13), protección de transformador de tres arrollamientos (403), protección de barra (404), protección de máquina (405), protección de cc de dos terminales (406), protección de cc multiterminal (407), protección de cc VSC (408), protección de FACTS (409), protección de shunt controlado (410), protección de máquina de inducción (513) |
| Dispositivos de rama | dispositivo de rama (301), dispositivo de transformador de dos arrollamientos (302), dispositivo de transformador de tres arrollamientos (303) |
| Otros | otro de máquina (relés y maniobras) (505), otro de rama (501), otro de transformador de dos arrollamientos (502), otro de transformador de tres arrollamientos (503), otro de barra (504), otro de cc de dos terminales (506), otro de cc multiterminal (507), otro de cc VSC (508), otro de FACTS (509), otro de shunt controlado (510), otro de carga (511), misceláneo, sin equipo (512), otro de máquina de inducción (513) |

- Las ENTRADAS y SALIDAS que se ofrecen son las del equipo de la clase. **Medición de barra** y **Medición de rama** (Master > Señales) leen tensión, frecuencia,
  ángulo, flujos o impedancia aparente de cualquier barra o rama; los números van en ICON.
- Generadores, cargas, cc, FACTS y shunts inyectan corriente en cada iteración de la red (T-ENTRY). El diagrama da potencias o corrientes y el código hace el resto.
- Protecciones y «otros» no tienen salidas: actúan con un bloque Fortran del usuario, que corre en el T-ENTRY una vez por paso.
- En los modelos de carga (12 y 13) PSSE pide que los caracteres 5 y 6 del nombre sean `BL`.

Lo que conviene saber (medido en las dos versiones):

- **Protección de máquina de inducción:** sale como 513. PSSE lee un modelo 413 pero nunca lo llama.
- **Generador eólico propio (101):** funciona con un control eléctrico propio, no con REECA1. Un control propio con REGCA1 sí funciona.
- **Señales entre modelos eólicos:** PSSE 36 no las pone en cero; si ningún modelo escribe, por ejemplo, la velocidad de la turbina, el que la lee recibe cualquier valor.

## Datos del equipo

En ramas y transformadores el modelo lee las barras y el identificador del encabezado de su registro .dyr. En los bloques se usan como un ICON más, con los nombres
`EQ_BARRA`, `EQ_BARRA2`, `EQ_BARRA3` y `EQ_ID`: no hace falta cargarlos en la planilla. Se escriben una sola vez, en «Datos del modelo… > Dónde se conecta» o en el .dyr.

Los relés de línea (`EQ_BARRA`, `EQ_BARRA2`, `EQ_ID`) y las máquinas de inducción (`EQ_ID`) los llevan además como ICON al final del registro: si ese .dyr se corrige
a mano, van los mismos valores en los dos lugares.

## Temporizadores

El bloque **Temporizador** (Master > Digitales) funciona como los de un PLC. Una entrada está activa si vale más de 0,5; Q vale 0 o 1 y ET es el tiempo contado, en segundos.
RESET manda sobre SET y puede quedar sin conectar. PT puede ser un número, un CON o una cuenta.

| Tipo | Q |
|---|---|
| TON | Se pone cuando SET lleva PT segundos seguidos; se va con SET |
| TOF | Sigue a SET y se apaga PT segundos después de que cae |
| TP | Al subir SET da un pulso de PT segundos, aunque SET caiga antes |
| TONR | Suma el tiempo con SET puesto, aunque se interrumpa; queda puesta hasta el RESET |
| SET/RESET | Un pulso en SET arranca la cuenta; al llegar a PT, Q queda puesta hasta el RESET |

Si SET cae o llega el RESET justo cuando se cumple el tiempo, TON no actúa. Q se puede llevar a su propio RESET: da un pulso de un paso y vuelve a empezar.
`ejemplos/SOBRECAR.json` es una protección de transformador: mide la corriente, temporiza, dispara una máquina y avisa.

![Sobrecarga](docs/img/digital.png)

## Enteros, reales y textos en los cables

Un cable lleva un real, un entero (verde) o un texto (marrón), según lo que lo alimenta:

- Una **Constante** con un ICON da lo que es el ICON; lo demás es real. En "Sale como" se puede pedir entero o real.
- **Real a entero** (redondea, trunca, o va al de abajo o al de arriba) y **Entero a real** convierten.
- Un bloque de Fortran recibe cada entrada con su tipo. En "los que son enteros" se anotan las entradas, salidas y memorias enteras.

Los bloques de cálculo trabajan con reales: un entero que les llega se pasa solo a real. Al revés no: donde hace falta un entero y llega un real, el editor avisa y
pide el bloque que convierte. Un texto sólo entra a un bloque de Fortran o de mensaje.

## Mensajes

El bloque **Mensaje** escribe en el registro de PSSE cuando ACTIVA pasa de 0,5: una vez, en cada cambio o en todos los pasos. Lleva las entradas que se quieran, y en el texto
los valores van entre llaves:

```
Disparo por {I:.1} A en la barra {NBAR}, circuito {CKT}, a los {TIEMPO:.3} s
```

`{I:.1}` es con un decimal y `{I}` con los que hagan falta. Se pueden nombrar las entradas, los CON e ICON, y `TIEMPO`, `DT`, `BARRA` y `MAQUINA`. PSSE agrega adelante el modelo, el
equipo y el tiempo. En un bloque de Fortran se logra lo mismo con `CALL AVISA('I = ' // TXT_REAL(I, 1) // ' en ' // TXT_ENTERO(NBAR))`.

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

Un ICON también puede llegar por cable: una Constante con su nombre, unida a una entrada del bloque, entra como entero o como texto. Así se le pasan los números
de barra y los identificadores a las rutinas de PSSE, por ejemplo `CALL WNDDAT(IBUS, JBUS, KBUS, CKT, "AMPS", CORRIENTE, IERR)`. Si a un identificador le llega un entero, el
editor lo avisa antes de compilar. `IERR` no hace falta declararlo, los comentarios van con `!` y `IF (X)` con un número vale si es distinto de cero.

En "Una vez por paso" se pueden pegar las líneas de un `.py` o `.idv`: `BAT_DIST_MACHINE_TRIP`, `BAT_DIST_BRANCH_TRIP` y `BAT_DIST_BUS_TRIP` (o `psspy.dist_…`, o `CALL DIST_…_TRIPAPI(…, IERR)`), también
detrás de un `IF (…)`. Se traducen a las rutinas de PSSE que funcionan desde un modelo, porque las `DIST_…_API` no sirven ahí: en 36 no hacen nada y en 34 sólo actúan en MODE 2. El código de error tiene los mismos valores. Las demás
`DIST_…API` se dejan como están, con un aviso.

**Dónde actúa** (el diagrama lo muestra debajo del bloque):

- **MODE 3:** con las salidas, antes de resolver la red. Es lo normal en un regulador o gobernador.
- **T-ENTRY:** apenas resuelta la red, una vez por paso. Es donde actúan los relés; hay que elegir una clase de protección u «otro»
  (por ejemplo, 505 para una máquina). El nombre del modelo no puede empezar con T.
- **MODE 2:** con las derivadas, después de resolver la red. No admite maniobras.

`ejemplos/RELE59.json` es un relé de sobretensión con temporizado.

![Relé](docs/img/rele.png)

## Pruebas del modelo

La pestaña **Pruebas** compila el modelo y lo corre en PSSE sobre una máquina con línea y barra infinita: escalón de VREF o GREF, escalón en vacío (ESTR), carga en
máquina aislada (GSTR), falla y régimen permanente. Los modelos de otros equipos usan una red de cuatro barras con ese equipo; los modelos que hagan falta
para que PSSE corra (el de la línea de cc, por ejemplo) se agregan solos. Muestra las curvas, el sobrepico y los tiempos. Se puede correr en las dos versiones, superponer la corrida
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

- FACTS: sólo en derivación. Un modelo de inducción da la potencia que toma la máquina; PSSE conserva la fuente que armó al convertir y el código la descuenta.
- Dispositivos de rama y transformador (301 a 303): actúan por maniobras, no cambian los parámetros de la rama.
- Un bloque guardado en Master se copia al modelo: si después cambia en Master, los modelos que ya lo usan no se enteran.
- El caso de prueba es chico: sirve para verificar el modelo, no reemplaza la prueba en la red real.

## Para quien toque el código

`app/nucleo` (documento, redes, expresiones), `app/catalogo` (bloques y señales), `app/fortran` (generador), `app/ensayo` (corridas en PSSE), `app/interfaz`.

```
py -3.14 -m pytest -q pruebas -m "not psse"   todo lo que no necesita PSSE (30 s): núcleo, código, clases, interfaz y panel
py -3.14 -m pytest -q pruebas -m psse         las pruebas del panel con PSSE de verdad (2 min)
py -3.14 pruebas/psse/validar.py       contra SEXS, TGOV1 e IEEET1 (con y sin saturación), en 34 y 36
py -3.14 pruebas/psse/propios.py       maniobras del Fortran del usuario contra las externas, y versión de ensayo
py -3.14 pruebas/psse/digitales.py     temporizadores, conversiones y mensajes paso a paso contra una cuenta aparte
py -3.14 pruebas/psse/textos.py        ICON de texto: PSSE los lee, los guarda y los relee sin cambios, en 34 y 36
py -3.14 pruebas/psse/funciones.py     funciones de transferencia contra cuentas propias (después de validar.py)
py -3.14 pruebas/psse/clases.py 34     las 51 clases en régimen y con una falla; después con 36, y con `comparar` para enfrentarlas. --solo: versión de ensayo
py -3.14 pruebas/psse/contraste.py     modelos de muestra contra GENCLS, la carga de PSSE y REGCA1 (después de clases.py 36)
py -3.14 pruebas/psse/curvas.py        tabla y saturación en todo su rango, con sus inversas (no usa PSSE)
```
