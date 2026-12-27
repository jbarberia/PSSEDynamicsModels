"""Cómo se lee y se escribe cada arreglo de PSSE en 34 (COMON4.INS) y en 36 (USE PSSDM)."""
import re

ESCALARES = ("SBASE", "DELT", "TIME")


def pos(base, n):
    return base if n == 0 else "%s+%d" % (base, n)


def _llave(t, i):
    """Posición después de la llave que cierra la que se abre en i."""
    n = 0
    for k in range(i, len(t)):
        n += (t[k] == "{") - (t[k] == "}")
        if n == 0:
            return k + 1
    raise ValueError(t)


class Dialecto:
    def __init__(self, version, var="MC", guarda=None):
        """var: índice del equipo en la subrutina. guarda: {campo de identificación: cómo se lee: un ICON o el encabezado}"""
        if version not in (34, 36):
            raise ValueError("Versión de PSSE no admitida: %s" % version)
        self.modulo = []                   # USE que se agregan a los de siempre
        self.version, self.nuevo, self.var, self.guarda = version, version == 36, var, guarda or {}

    # bloque de declaraciones iniciales
    @property
    def inicio(self):
        return self.modulo + ["USE PSSDM", "USE ELEMBLOCKS", "", "IMPLICIT NONE"] if self.nuevo else self.modulo + ["INCLUDE 'COMON4.INS'"]

    def lee(self, arreglo, indice):
        return ("GET_%s(%s)" if self.nuevo else "%s(%s)") % (arreglo, indice)

    def escalar(self, nombre):
        return "GET_%s()" % nombre if self.nuevo else nombre

    def pone(self, arreglo, indice, valor):
        return "CALL SET_%s(%s, %s)" % (arreglo, valor, indice) if self.nuevo else "%s(%s) = %s" % (arreglo, indice, valor)

    def con(self, n):
        return self.lee("CON", pos("J", n))

    def icon(self, n):
        return self.lee("ICON", pos("M", n))

    def senal(self, plantilla):
        """{X}: arreglo X con el índice del equipo. {X:i}: con el índice i. {=X:valor} o {=X:valor:i}: lo escribe. {#X}: dato de identificación."""
        r, i = "", 0
        while True:
            k = plantilla.find("{", i)
            if k < 0:
                return r + plantilla[i:]
            f = _llave(plantilla, k)
            r, x, i = r + plantilla[i:k], plantilla[k + 1:f - 1], f
            if x[0] == "#":
                r += self.guarda[x[1:]]
            elif x[0] == "=":
                n, v = x[1:].split(":", 1)
                m = re.search(r":([\w+, ]+)\Z", v)
                r += self.pone(n, m.group(1) if m else self.var, self.senal(v[:m.start()] if m else v))
            else:
                n, _, indice = x.partition(":")
                r += self.escalar(n) if n in ESCALARES else self.lee(n, indice or self.var)

    @property
    def describe(self):
        """Arreglos con descripción en MODE 8. PSSE 34 sólo tiene CON e ICON."""
        return ("CON", "ICON", "STATE", "VAR") if self.nuevo else ("CON", "ICON")
