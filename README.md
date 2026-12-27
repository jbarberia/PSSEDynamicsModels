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
| Girar y espejar | Ctrl+R y Ctrl+M |
| Vista | Ctrl+rueda acerca, botón central desplaza, Ctrl+0 muestra todo |

Los errores salen abajo; con un clic se va al bloque.

## Pruebas del modelo

La pestaña **Pruebas** compila el modelo y lo corre en PSSE sobre una máquina con línea y barra infinita: escalón de VREF o GREF, escalón en vacío (ESTR), carga en
máquina aislada (GSTR), falla y régimen permanente. Muestra las curvas, el sobrepico y los tiempos. Se puede correr en las dos versiones, superponer la corrida
anterior y comparar con otro modelo pegando su registro `.dyr`.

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

- Modelos de máquina: excitación, gobernador, estabilizador y limitadores. No hay modelos de red, eólicos, HVDC ni misceláneos.
- No hay lectura de otra barra. Un grupo ordena el dibujo; no es un bloque reutilizable con entradas propias.
- El caso de prueba tiene una sola máquina: sirve para verificar el modelo, no reemplaza la prueba en la red real.

## Para quien toque el código

`app/nucleo` (documento, redes, expresiones), `app/catalogo` (bloques y señales), `app/fortran` (generador), `app/ensayo` (corridas en PSSE), `app/interfaz`.

```
py -3.14 -m pytest -q pruebas          interfaz, núcleo y dos pruebas con PSSE
py -3.14 pruebas/psse/validar.py       contra SEXS, TGOV1 e IEEET1 (con y sin saturación), en 34 y 36
py -3.14 pruebas/psse/funciones.py     funciones de transferencia contra cuentas propias (después de validar.py)
py -3.14 pruebas/psse/curvas.py        tabla y saturación en todo su rango, con sus inversas (no usa PSSE)
```
