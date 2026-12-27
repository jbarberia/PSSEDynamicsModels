"""Expresiones de los parámetros: números, nombres de CON/ICON y cuentas. Se traducen a Fortran."""
import ast
import re

_OPER = {ast.Add: ("+", 1), ast.Sub: ("-", 1), ast.Mult: ("*", 2), ast.Div: ("/", 2), ast.Pow: ("**", 4)}


class ErrorExpresion(ValueError):
    pass


def _arbol(texto):
    texto = str(texto).strip()
    if not texto:
        raise ErrorExpresion("está vacío")
    if re.search(r"\d,\d", texto):
        raise ErrorExpresion("«%s»: usar punto decimal" % texto)
    try:
        return ast.parse(texto, mode="eval").body
    except (SyntaxError, ValueError):
        raise ErrorExpresion("no se entiende «%s»" % texto)


CAMPO = r"\{\s*([A-Za-z]\w*)\s*(?::\s*\.?(\d)f?\s*)?\}"        # {NOMBRE} o {NOMBRE:.2} en un mensaje
LARGO_TEXTO = 12              # el de CHRICN en PSSE 34 y 36


def texto_de(v):
    """Contenido de un texto entre comillas, o None si no lo es."""
    m = re.fullmatch(r"\s*(?:'([^'\"]*)'|\"([^'\"]*)\")\s*", str(v))
    return None if not m else m.group(1) if m.group(1) is not None else m.group(2)


def valor_icon(v):
    """Un ICON guarda un entero (int) o un texto entre comillas (str)."""
    t = texto_de(v)
    if t is None:
        return int(str(v).strip())
    if not t.strip() or len(t) > LARGO_TEXTO or not t.isascii() or not t.isprintable():
        raise ValueError("el texto va de 1 a %d caracteres, sin acentos ni comillas" % LARGO_TEXTO)
    return t


def nombres_en(texto):
    try:
        return {n.id.upper() for n in ast.walk(_arbol(texto)) if isinstance(n, ast.Name)}
    except ErrorExpresion:
        return set()


def puntos(texto):
    """«x,y; x,y» -> [(x, y)], cada uno una expresión."""
    r = []
    for t in str(texto).split(";"):
        if t.strip():
            q = [x.strip() for x in t.split(",")]
            if len(q) != 2 or not all(q):
                raise ErrorExpresion("cada punto lleva un X y un Y, con punto decimal: «%s»" % t.strip())
            r.append(tuple(q))
    if not 2 <= len(r) <= 20:
        raise ErrorExpresion("la tabla lleva de 2 a 20 puntos")
    return r


def nombres_param(p, texto):
    """CON e ICON que usa un parámetro del catálogo."""
    if p.clase == "puntos":
        return set().union(*(nombres_en(x) for x in re.split("[,;]", str(texto)) if x.strip()))
    if p.clase == "mensaje":
        return {m.group(1).upper() for m in re.finditer(CAMPO, str(texto))}
    if p.clase == "codigo":
        return identificadores(texto)
    return nombres_en(texto) if p.clase in ("expresion", "icon") else set()


def real(v):
    """Número real en Fortran, sin perder cifras."""
    t = repr(float(v)).upper()
    if not abs(float(v)) < 3.4e38:             # el rango de REAL; también descarta NAN
        raise ErrorExpresion("número fuera de rango")
    if "E" in t and "." not in t:
        t = t.replace("E", ".0E")
    return t


def constante(texto):
    """Valor si la expresión es sólo numérica; None si depende de un CON o ICON."""
    if nombres_en(texto):
        return None
    try:
        return float(eval(compile(ast.Expression(_revisa(_arbol(texto))), "", "eval"), {"__builtins__": {}}))
    except (ErrorExpresion, ArithmeticError, TypeError, OverflowError):
        return None


def _revisa(nodo):
    traducir_nodo(nodo, lambda n: "X")
    return nodo


def traducir_nodo(nodo, acceso):
    def ir(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return real(n.value), 9
        if isinstance(n, ast.Name):
            return acceso(n.id.upper()), 9
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            t, p = ir(n.operand)
            if isinstance(n.op, ast.UAdd):
                return t, p
            return "-" + (t if p > 1 and not t.startswith("-") else "(%s)" % t), 1
        if isinstance(n, ast.BinOp) and type(n.op) in _OPER:
            s, p = _OPER[type(n.op)]
            a, pa = ir(n.left)
            b, pb = ir(n.right)
            a = a if pa > p or (pa == p and p < 4) else "(%s)" % a
            b = b if pb > p and not b.startswith("-") else "(%s)" % b
            return ("%s%s%s" if p == 4 else "%s %s %s") % (a, s, b), p
        raise ErrorExpresion("sólo se admiten números, nombres de CON o ICON y + - * / **")
    return ir(nodo)


def traducir(texto, acceso):
    """Fortran listo para usar como argumento. acceso(NOMBRE) devuelve cómo se lee ese CON o ICON."""
    return traducir_nodo(_arbol(texto), acceso)[0]


def como_factor(texto):
    """Encierra entre paréntesis lo que no se puede usar directo como factor."""
    return texto if re.fullmatch(r"[A-Z0-9_.]+(\([^()]*\))?", texto) else "(%s)" % texto


def identificadores(codigo):
    """Nombres que aparecen en un trozo de Fortran, sin contar textos ni comentarios."""
    r = set()
    for linea in str(codigo).splitlines():
        r |= set(re.findall(r"(?<![\w.])[A-Z]\w*", re.sub(r"'[^']*'|\"[^\"]*\"|!.*$", " ", linea).upper()))
    return r


def sustituir(texto, mapa):
    """Cambia todos los nombres a la vez por la expresión que les toca."""
    def cambia(m):
        v = mapa.get(m.group(0).upper())
        if v is None:
            return m.group(0)
        return v if re.fullmatch(r"\w+(\.\d*)?", v) else "(%s)" % v
    return re.sub(r"(?<![\w.])[A-Za-z]\w*", cambia, str(texto))


def renombrar(texto, viejo, nuevo, mensaje=False):
    if mensaje:                    # en un mensaje sólo cambia lo que está entre llaves
        return re.sub(r"(\{\s*)%s(?=\s*[:}])" % re.escape(viejo), lambda m: m.group(1) + nuevo, str(texto), flags=re.I)
    return re.sub(r"(?<![\w.])%s(?!\w)" % re.escape(viejo), nuevo, str(texto), flags=re.I)
