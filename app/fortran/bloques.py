"""Fortran de cada bloque, para calcular (MODE 2 y 3) y para inicializar (MODE 1).
Los nombres y el orden de los argumentos son los de ELEMBLOCKS (manual PAGV2, capítulo 24)."""
from ..nucleo.expresiones import como_factor as F

ARGUMENTOS = {"INTEGRADOR": ("T",), "RETARDO": ("K", "T"), "ADELANTO": ("K", "T1", "T2"), "WASHOUT": ("K", "T"),
              "PI": ("KP", "KI"), "PID": ("KP", "KI", "KD", "TD")}
INTEGRAN = ("INTEGRADOR", "PI", "PID")


def acotar(x, p):
    return "MAX(%s, MIN(%s, %s))" % (p["VMIN"], p["VMAX"], x)


def funcion(c, p, modo, senal, ks):
    nombre = ("NW" if c.limitado else "") + c.bloque.funcion + "_MODE%d" % modo
    args = [p[a] for a in ARGUMENTOS[c.tipo]]
    if c.limitado:
        args += [p["VMAX"], p["VMIN"]]
    args += [senal] + ks + (["IERR"] if modo == 1 else [])
    return "%s(%s)" % (nombre, ", ".join(args))


def signos(c):
    return c.params["SIGNOS"]


def _suma(terminos):
    t = "".join((" + " if s == "+" else " - ") + v for s, v in terminos)
    return t[3:] if t.startswith(" + ") else "-" + t[3:]


def directo(c, p, e):
    """Salida de un bloque sin estados a partir de sus entradas."""
    t = c.tipo
    if t == "GANANCIA":
        return "%s * %s" % (F(p["K"]), e[0])
    if t == "SUMADOR":
        return _suma(zip(signos(c), e))
    if t == "PRODUCTO":
        return "%s * %s" % (e[0], e[1])
    if t == "COCIENTE":
        return "%s / %s" % (e[0], e[1])
    if t == "LIMITADOR":
        return acotar(e[0], p)
    if t in ("MAXIMO", "MINIMO"):
        return "%s(%s)" % (t[:3], ", ".join(e))
    if t == "BANDA":
        return "MAX(%s - %s, 0.0) + MIN(%s - %s, 0.0)" % (e[0], F(p["ALTO"]), e[0], F(p["BAJO"]))
    if t == "SELECTOR":
        return "MERGE(%s, %s, %s == 0)" % (e[0], e[1], p["ICON"])
    raise KeyError(t)


def inverso(c, p, e, n, sal):
    """Entrada n (la única desconocida) que hace que la salida valga `sal`."""
    t = c.tipo
    if t == "GANANCIA":
        return "%s / %s" % (sal, F(p["K"]))
    if t == "SUMADOR":
        s = signos(c)
        if s[n] == "+":
            return _suma([("+", sal)] + [("-" if x == "+" else "+", v) for i, (x, v) in enumerate(zip(s, e)) if i != n])
        otros = [(x, v) for i, (x, v) in enumerate(zip(s, e)) if i != n]
        return _suma(sorted(otros + [("-", sal)], key=lambda q: q[0] != "+"))
    if t == "PRODUCTO":
        return "%s / %s" % (sal, e[1 - n])
    if t == "COCIENTE":
        return "%s * %s" % (sal, e[1]) if n == 0 else "%s / %s" % (e[0], sal)
    if t in ("LIMITADOR", "MAXIMO", "MINIMO", "SELECTOR"):
        return sal
    if t == "BANDA":
        return "%s + MERGE(%s, MERGE(%s, 0.0, %s < 0.0), %s > 0.0)" % (sal, p["ALTO"], p["BAJO"], sal, sal)
    raise KeyError(t)
