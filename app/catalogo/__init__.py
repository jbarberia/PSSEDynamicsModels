"""Catálogo de bloques. Sin Qt: puertos, parámetros y estados de cada bloque."""
from .bloques import BLOQUES, FAMILIAS, Bloque, Parametro, Puerto
from .senales import CLASES, ENTRADAS, SALIDAS

__all__ = ["BLOQUES", "FAMILIAS", "Bloque", "Parametro", "Puerto", "CLASES", "ENTRADAS", "SALIDAS"]
