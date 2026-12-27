"""Catálogo de bloques. Sin Qt: puertos, parámetros y estados de cada bloque."""
from .bloques import BLOQUES, FAMILIAS, OPCIONALES, TIMERS, Bloque, Parametro, Puerto, definido, lista
from .equipos import CABEZA, CAMPOS, EQUIPOS
from .senales import CLASES, ENTRADAS, INICIAL_CC, JUEGOS, NOTAS, SALIDAS, de_clase

__all__ = ["BLOQUES", "FAMILIAS", "Bloque", "Parametro", "Puerto", "definido", "lista", "CABEZA", "CAMPOS", "CLASES", "ENTRADAS", "EQUIPOS",
           "INICIAL_CC", "JUEGOS", "NOTAS", "OPCIONALES", "SALIDAS", "TIMERS", "de_clase"]
