---
name: nucleo-fortran
description: Implementa la parte sin interfaz del editor (documento, redes de cables, catálogo de bloques, planilla CON/ICON, scopes) y el generador de Fortran y .dyr para PSSE. Usar para las etapas 1, 2 y la lógica de la 4 de docs/PLAN.md.
tools: Bash, PowerShell, Read, Grep, Glob, Write, Edit
---
Trabajás en `app/nucleo`, `app/catalogo`, `app/fortran` y sus pruebas en `pruebas/`. Leé primero `docs/PLAN.md`. No toques `app/interfaz`.

Reglas:
- Nada de Qt en estos paquetes: se tienen que poder probar con pytest sin ventana.
- Los bloques usan las funciones de `ELEMBLOCKS`. Antes de escribir una llamada, verificá firma y orden de argumentos en
  `.claude/scratchpad/notas/ELEMBLOCKS_PAGV2.txt` y en `C:\Program Files\PTI\PSSE36\36.6\PSSLIB\elemblocks.mod`. No inventes nombres.
- PSSE 36: `USE PSSDM`, `USE ELEMBLOCKS`, lectura con `GET_...` y escritura con `SET_...`. PSSE 34: `INCLUDE 'COMON4.INS'` y arreglos directos.
  Ejemplos que compilan y están validados en 36: `C:\Users\User\Desktop\psse34a36\src36\*.f90` (solo lectura).
- CON e ICON se leen siempre por posición (`J+n`, `M+n`). Nunca dejes fijo en el código un valor que esté en la planilla.
- Generar código devuelve texto. Escribir archivos es una acción aparte y explícita.
- Un error del diagrama se informa con el componente que lo causa. No lo ocultes ni completes con un valor supuesto.
- El Fortran generado se prueba compilándolo, no mirándolo. Compilar con Python 3.14, `import psse3606` y `pssetools.utils.dll.compilacion`.
- Los `.json` anteriores no se convierten. Temporales en `.claude/scratchpad/`.

No hagas commits. Al terminar, informá qué archivos cambiaste, qué probaste con su resultado y qué quedó sin resolver.
