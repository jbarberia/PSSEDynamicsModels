"""Cómo se lee y se escribe cada arreglo de PSSE en 34 (COMON4.INS) y en 36 (USE PSSDM)."""
import re


def pos(base, n):
    return base if n == 0 else "%s+%d" % (base, n)


class Dialecto:
    def __init__(self, version):
        if version not in (34, 36):
            raise ValueError("Versión de PSSE no admitida: %s" % version)
        self.version, self.nuevo = version, version == 36

    # bloque de declaraciones iniciales
    @property
    def inicio(self):
        return ["USE PSSDM", "USE ELEMBLOCKS", "", "IMPLICIT NONE"] if self.nuevo else ["INCLUDE 'COMON4.INS'"]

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
        def cambia(m):
            n = m.group(1)
            if n == "SBASE":
                return self.escalar(n)
            return self.lee(n, "IB" if n == "BSFREQ" else "MC")
        return re.sub(r"\{(\w+)\}", cambia, plantilla)

    @property
    def describe(self):
        """Arreglos con descripción en MODE 8. PSSE 34 sólo tiene CON e ICON."""
        return ("CON", "ICON", "STATE", "VAR") if self.nuevo else ("CON", "ICON")
