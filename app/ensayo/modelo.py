"""Prepara un modelo para el caso de prueba: dónde se conecta, qué lo acompaña y qué barras mide."""
from collections import namedtuple

from . import caso
from ..catalogo import CLASES
from ..fortran.red import RESERVA
from ..nucleo import Documento
from ..plantillas import acompanan, plantilla

# estas clases usan el caso de una máquina (caso.raw), donde andan también los ensayos de PSSE en vacío y aislado
DE_MAQUINA = {"EXC": "EXC", "GOV": "GOV", "STAB": "STAB", "UEL": "MINXL", "OEL": "MAXXL", "REL": "REL"}
_SEXS = "1 'SEXS' 1 0.1 10.0 100.0 0.05 0.0 5.0 /\n"
Preparado = namedtuple("Preparado", "doc lugar equipo fijos otros notas")


def reserva(clase):
    """Nombres de las VAR que el código usa por su cuenta, antes de las del diagrama."""
    return [n for n, _ in RESERVA.get(CLASES[clase].equipo, ())]


def preparar(doc):
    """equipo: el que tiene que tener la red, o None. fijos: registros de PSSE. otros: modelos de muestra que se compilan juntos."""
    d = Documento.de_dict(doc.a_dict())
    q, tipo = CLASES[doc.clase].equipo, doc.lugar["TIPO"]
    if doc.clase in DE_MAQUINA:
        lugar, equipo, barras = {"BARRA": "1", "ID": "1"}, None, ("1", "2")
        fijos, otros = "" if doc.clase in ("EXC", "GOV") else _SEXS, ()
    else:
        lugar, equipo = caso.lugar(q, tipo), caso.red(q, tipo)
        barras = ("3", "4") if equipo != "XMAQ" and equipo != "MAQ" else ("1", "3")
        fijos, otros = acompanan(doc.clase, tipo)
    notas = []
    for c in list(d.plano().componentes.values()):
        for p, b in {"BARRA": (("NUMERO", barras[0]),), "RAMA": (("DESDE", barras[0]), ("HASTA", barras[1]))}.get(c.tipo, ()):
            for f in d.icon:
                if f.nombre == c.params[p] and f.valor != b:
                    f.valor = b
                    notas.append("En el caso de prueba, %s vale %s" % (f.nombre, b))
    return Preparado(d, lugar, equipo, fijos, [plantilla(k, "ZQ" + k) for k in otros], notas)
