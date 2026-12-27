"""Qué lleva cada cable: un real, salvo que lo que lo alimenta dé un entero o un texto."""
from ..catalogo import lista
from .expresiones import texto_de


def salida(doc, c, puerto):
    """ENTERO, TEXTO o REAL."""
    if c.tipo == "CONSTANTE":
        v, t = c.params["VALOR"].strip(), c.params["TIPO"]
        fila = next((f for f in doc.icon + doc.icon_propios() if f.nombre == v.upper()), None)
        if texto_de(v) is not None or fila and texto_de(fila.valor) is not None:
            return "TEXTO"
        return "ENTERO" if t == "ENTERO" or t == "AUTO" and fila else "REAL"
    if c.tipo == "A_ENTERO" or c.tipo == "FORTRAN" and puerto in lista(c.params["ENTEROS"]):
        return "ENTERO"
    return "REAL"


def tipos(doc, redes, abiertos=()):
    """{red: ENTERO o TEXTO}; las que no están son reales."""
    r = {}
    for red, e in redes.emisor.items():
        if not e:
            continue
        c = doc.componentes[e[0]]
        t = salida(doc, c, e[1])
        n = c.tipo[1:]
        if c.definido and n in doc.bloques and n not in abiertos:      # lo que sale de un bloque propio se mira adentro
            from .redes import Redes
            d = doc.bloques.interior(n)
            q = Redes(d)
            t = tipos(d, q, abiertos + (n,)).get(q.red_de.get((e[1], "E1")), "REAL")
        if t != "REAL":
            r[red] = t
    return r
