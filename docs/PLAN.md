# Plan: editor estilo PSCAD

Estado (2026-12-27): **etapas 1 a 6 terminadas**, más grupos y pestaña de pruebas, pedidos después. Lo pedido: pestañas estilo PSCAD con una de máster para copiar y pegar bloques, pestañas inferiores
para diagrama y código, CON e ICON en planilla, VAR registradas con scopes y cables con Ctrl+W.

## Qué había al empezar

| Parte | Estado | Qué se hace |
|---|---|---|
| Ventana (`main.py`, 489 líneas) | Una escena, propiedades y paneles acoplables | Se reescribe: varios documentos y pestañas |
| Bloques (`app/blocks/`) | Dibujo, datos y Fortran en la misma clase | Se separan: catálogo sin Qt y dibujo aparte |
| Conexiones (`core.py`) | Curva directa entre dos puertos | Se reemplazan por cables ortogonales con vértices |
| Copiar, pegar, deshacer | No existen | Nuevos |
| Tabla CON/ICON/STATE/VAR | Informativa: editarla no cambia el código | Se reemplaza por la planilla, que pasa a mandar |
| Generador (`codegen.py`) | **No compila en PSSE 36** | Se rehace con los bloques oficiales |

Defectos del generador encontrados al revisarlo, con `sexs.json`:
1. No compila en 36.6: usa `COMON4.INS` y asigna `EFD(I)` y `CON_DSCRPT(...)`, que en 36 se escriben con `SET_EFD` y `SET_CON_DSCRPT`.
2. `LEADLAG_MODE*` y `WASHOUT_MODE*` no existen: en `ELEMBLOCKS` son `LDLG_MODE*` y `WSHOUT_MODE*`. Con límite no windup, sólo existen `NWINT`, `NWLAG`,
   `NWLDLG`, `NWPI`, `NWPIB`, `NWPIPW` y `NWPID`; el washout no tiene versión con límite.
3. El valor escrito en un bloque queda fijo en el código, aunque se anuncie como CON. Y si se escribe `CON(J+2)`, ese texto va al `.dyr`.
4. El `.dyr` de un USRMDL no lleva `'USRMDL'`, IC, IT ni las cantidades de ICON, CON, STATE y VAR.
5. El PID usa dos estados (K y K1) y se reserva uno: pisa el estado siguiente.
6. La inicialización pone el sumador como comentario (no despeja la referencia) y el washout va al revés: se inicializa con la entrada.
7. Un lazo cerrado se ordena de cualquier manera y sin aviso.
8. `USRMDL(MC, ISLOT)` usa después `I`, que nunca recibe valor.
9. La vista previa reescribe `<modelo>.f90` en la carpeta actual con cada cambio, y sus errores se ocultan (`except: pass`).

## Diseño

```
┌ Master │ SEXS ✕ │ MIAVR ✕ │ + ────────────────────────┐   arriba: biblioteca y un documento por modelo
│                                                        │
│                 (lienzo con grilla)                    │   Ctrl+W cable · Ctrl+C/X/V · Ctrl+Z/Y · Ctrl+R rotar
│                                                        │
├ Diagrama │ CON e ICON │ VAR y STATE │ Fortran │ DYR ─ Pruebas ┤   abajo: vistas del modelo activo
└ Mensajes: errores y avisos, con clic al componente ────┘
```

**Master.** Mismo lienzo, sólo lectura, con los bloques por familia. Se selecciona, Ctrl+C, y Ctrl+V en el modelo; también se puede arrastrar.
Copiar entre dos modelos funciona igual, con sus cables internos. Al pegar se renombra lo repetido.

**Cables.** Ctrl+W entra y sale del modo cable. Clic inicia, cada clic agrega un vértice, clic derecho o doble clic termina, Esc cancela. Los tramos son
horizontales o verticales y van a la grilla. Conecta por contacto: extremo sobre un puerto, o sobre otro cable (se marca el nodo). Dos cables que sólo se
cruzan no se conectan. Al mover un bloque, sus cables lo siguen. Una red con dos salidas, o un puerto suelto, se informa.

**CON e ICON.** Planilla con nombre, valor, unidad y descripción. Fila = posición: `KA` en la fila 3 es `CON(J+2)`. Pega y copia desde Excel. En los bloques se
escribe el nombre (`KA`), un número fijo o una cuenta (`1.0/TA`). Renombrar en la planilla actualiza los bloques. El valor sale al `.dyr`; el código sólo
usa la posición. Un nombre inexistente o sin usar se avisa.

**Scopes.** Componente que se apoya en un cable. Cada scope tiene nombre y descripción y registra esa señal en `VAR(L+n)`, con su texto en MODE 8. El orden se
ve y se cambia en "VAR y STATE". Los STATE se asignan solos.

## Arquitectura

```
app/nucleo/      sin Qt: documento, componentes, cables, redes, planilla, validación, comandos de deshacer
app/catalogo/    un archivo por bloque: puertos, parámetros, estados y qué función de ELEMBLOCKS usa
app/fortran/     orden de cálculo, inicialización, escritura para 34 y 36, .dyr
app/ensayo/      corridas de prueba en PSSE
app/interfaz/    ventana, lienzo, dibujo de bloques, modo cable, planilla, vistas de código
pruebas/         pytest
```

- Formato: `.json` propio (posiciones, rotación, cables con vértices, planilla y scopes). Los `.json` anteriores no se convierten (decisión del usuario).
- Se mantiene PyQt5, que ya está instalado con Python 3.14.
- Orden de cálculo: un bloque cuya salida depende sólo de su estado (integrador, retardo) corta el lazo. Un lazo algebraico es un error que muestra el camino.
- Inicialización (MODE 1): se parte de las salidas conocidas (EFD, PMECH…) y de las entradas medidas, y se despeja hacia atrás. Lo que quede sin despejar,
  o con dos valores posibles, se informa. Límites violados al inicio: aviso en PSSE.

## Etapas

| # | Entrega | Se da por terminada cuando |
|---|---|---|
| 1 | Núcleo y catálogo | Un SEXS armado por código se guarda y se reabre igual; redes probadas sin interfaz |
| 2 | Generador Fortran y `.dyr` | Todos los bloques compilan en 34 y en 36 sin errores |
| 3 | Lienzo: pestañas, Master, copiar/pegar, deshacer, Ctrl+W | Se arma SEXS desde cero sólo con mouse y teclado, en una prueba automática |
| 4 | Planilla CON/ICON y scopes | Un cambio en la planilla llega al código y al `.dyr`; un scope aparece como VAR en PSSE |
| 5 | Validación en PSSE | El SEXS generado coincide con el SEXS estándar: régimen permanente, escalón de VREF y falla. También un modelo con lazo, washout y límites |
| 6 | README y captura | Uso explicado |
| 7 | Grupos (Ctrl+G) | Se mueven, copian y borran juntos |
| 8 | Pestaña Pruebas | Compila, corre en PSSE 34 o 36 y grafica; mismo resultado que el modelo estándar |

Las etapas 2 y 3 dependen de la 1, y son independientes entre sí.

## Agentes (`.claude/agents/`)

| Agente | Se ocupa de | No toca |
|---|---|---|
| `nucleo-fortran` | `app/nucleo`, `app/catalogo`, `app/fortran` | `app/interfaz` |
| `interfaz-pscad` | `app/interfaz`, `main.py` | generador |
| `probador-psse` | `pruebas/`, compilar y simular; informa, no corrige | código de `app/` |

`.claude/scratchpad/` es temporal y no se versiona. Firmas oficiales de los bloques: `.claude/scratchpad/notas/ELEMBLOCKS_PAGV2.txt` (extracto del manual, no publicar).

## Fuera de alcance por ahora
Línea de retardo.

## Decisiones
- PSSE de destino: 34 y 36, con selector y 36 por defecto (usuario, 2026-12-27).
- Trabajo en la rama `editor-pscad`; los cambios anteriores quedaron en su primer commit (usuario, 2026-12-27).

## Resultados (2026-12-27)
- `validar.py`: 36 controles, todos cumplen. SEXS, TGOV1 e IEEET1 armados en el editor contra los estándar: diferencia menor a 0,01 % en 34 y en 36. Deriva en régimen: 0,0002 % como máximo.
- `funciones.py`: PI, washout, integrador con lazo y PID contra cuentas propias: hasta 1,4 % (el PID, por el paso de 5 ms frente a su derivador de 50 ms).
- PSSE usa una carpeta temporal común para compilar: no se compila en 34 y 36 a la vez.

## Bloques propios, Fortran del usuario y prueba del modelo solo (2026-12-27, hecho)

- Bloque propio: `#NOMBRE`, con su interior en `doc.bloques`; se desarma con `nucleo/plano.py` antes de generar. Master los guarda en `biblioteca/`.
- Medido en PSSE 34 y 36: las `DIST_…_TRIPAPI` llamadas desde un modelo no hacen nada en 36 y en 34 sólo actúan en MODE 2. `GENTRP`, `LINTRP` y `BSDSCN1`
  en MODE 3 o en el T-ENTRY dan lo mismo que la maniobra externa. El T-ENTRY, en modelos de máquina, sólo se admite con IC 505; con IT 2 se llama una vez por paso.
- `GENTRP` va con el número de barra, aunque la ayuda de PSSE 36 diga índice: medido en las dos versiones con las barras 4021, 300 y 70 (`propios.py`).
- ICON de texto: se guarda entre comillas y se lee con `CHRICN`, de 12 caracteres en 34 y 36. PSSE los lee, los vuelve a escribir y los relee igual (`textos.py`).
  Un modelo 503 (otro de transformador de tres arrollamientos) corre bien, pero en la prueba DYDA y DOCU no lo listaron en ninguna de las dos versiones.
- Temporizador: `fortran/timer.py` lo arma como un bloque de Fortran con memorias. Medido en 34 y 36 (`digitales.py`): 0 pasos distintos de la cuenta aparte.
- Tipo de cada cable: `nucleo/tipos.py`, el mismo para el dibujo y el generador. La versión de ensayo no lista las señales enteras: no se perturban.
- Mensajes: `fortran/mensaje.py` arma el texto por partes, según el tipo de cada valor.
- Versión de ensayo: `generar(doc, version, prueba)` agrega ICON, CON y VAR al final; no cambia el código que se exporta.

## Todas las clases del curso (2026-12-27, hecho)

- `catalogo/equipos.py`: argumentos, índices, registro `.dyr` y «en servicio» de cada equipo. `catalogo/senales.py`: señales y las 51 clases, por datos.
  `fortran/red.py`: inyección a la red. `plantillas.py`: un modelo de muestra por clase. `ensayo/caso.py` y `modelo.py`: red de prueba con cada equipo.
- `clases.py`: 54 casos (la señal auxiliar, con sus cuatro equipos) en 34 y 36. Quietos en régimen, el arranque no cambia el flujo, cada relé actúa una vez y las dos
  versiones coinciden. `contraste.py`: generador clásico contra GENCLS 0,23 %; carga contra la de PSSE, igual; convertidor propio contra REGCA1 1,25 %.
- Medido:
  - `CURNT` sólo existe en el T-ENTRY. En MODE 1 el T-ENTRY se llama antes que el programa principal.
  - `ISORCE` va en base del sistema y `ZSORCE` en base de la máquina.
  - Antes de MODE 2, PSSE repone `ECOMP = ETERM`: un compensador tiene que escribir también ahí.
  - Con T <= 2 DELT los bloques de ELEMBLOCKS dejan pasar la entrada: el integrador se escribe con T = 1 y la entrada dividida por T.
  - `FCTSTAT` (36) es verdadero con el FACTS bloqueado; `SWSSTAT`, con el shunt en servicio.
  - Un registro 413 se lee, pero PSSE llama en su lugar al modelo de protección anterior. Con REECA1, PSSE no toma `ISORCE` de un generador del usuario.
  - En 36 las variables eólicas que nadie escribe tienen basura, y no hay forma de escribir PAC y QAC de una multiterminal.
