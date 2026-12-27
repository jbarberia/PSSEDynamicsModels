"""Dibujo de componentes y cables. Un paso de grilla son 10 unidades de escena."""
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetricsF, QPainterPath, QPen, QPolygonF, QTextLayout, QTextOption

from ..nucleo.documento import girar
from ..nucleo.expresiones import ErrorExpresion, constante, puntos
from ..nucleo.tipos import tipos

G = 10
TINTA, CABLE, TENUE = QColor("#16325c"), QColor("#1b1b1b"), QColor("#5d6b7e")
RELLENO, SELECCION, MAL = QColor("#ffffff"), QColor("#e07b00"), QColor("#c62828")
TIPO = {"ENTERO": QColor("#1b7f3b"), "TEXTO": QColor("#9a4b00")}      # cables que no llevan un real
COLOR = {"Digitales": QColor("#eaf6fb"), "Señales": QColor("#eaf3ec"), "Aritmética": QColor("#ffffff"), "Dinámicos": QColor("#eef3fb"),
         "No lineales": QColor("#fbf4e6"),
         "Propios": QColor("#f4eefb"), "Mis bloques": QColor("#e6f3f5")}


def rect(c):
    """Rectángulo del cuerpo en escena."""
    a, h = c.bloque.medidas(c.params)
    if c.tipo == "NOTA":                   # no gira: el texto se tiene que poder leer
        return QRectF(c.x * G, c.y * G, a * G, h * G)
    x0, y0, x1, y1 = -a / 2, -h / 2, a / 2, h / 2
    if c.tipo == "SCOPE":
        x0, y0, x1, y1 = -2, -5, 2, -2
    elif c.tipo == "ETIQUETA":
        x0, y0, x1, y1 = 0, -1, max(4, len(c.params["NOMBRE"]) * 0.8 + 1.4), 1
    p, q = girar(x0, y0, c.rot, c.espejo), girar(x1, y1, c.rot, c.espejo)
    r = QRectF(QPointF(p[0] * G, p[1] * G), QPointF(q[0] * G, q[1] * G)).normalized()
    return r.translated(c.x * G, c.y * G)


def zona(c):
    """Todo lo que ocupa el componente, incluidos el nombre y los puertos."""
    if c.tipo == "NOTA":
        return rect(c).adjusted(-3, -3, 3, 3)
    r = rect(c).adjusted(-6, -16, 6, 14)
    for p in c.puertos():
        r = r.united(QRectF(p.x * G - 4, p.y * G - 4, 8, 8))
    return r


def _fuente(tam, italica=False):
    f = QFont("Segoe UI")
    f.setPixelSize(tam)
    f.setItalic(italica)
    return f


def _texto(p, r, t, tam=11, color=TINTA, alinear=Qt.AlignCenter, italica=False, minimo=7):
    """Escribe achicando la letra hasta que entre; si aun así no entra, recorta."""
    while tam > minimo and QFontMetricsF(_fuente(tam, italica)).horizontalAdvance(t) > r.width():
        tam -= 1
    f = _fuente(tam, italica)
    p.setFont(f)
    p.setPen(color)
    p.drawText(r, int(alinear) | Qt.TextSingleLine, QFontMetricsF(f).elidedText(t, Qt.ElideRight, r.width() + 0.5))


def _fraccion(p, r, arriba, abajo):
    m = r.center().y()
    _texto(p, QRectF(r.left() + 3, m - 16, r.width() - 6, 15), arriba)
    _texto(p, QRectF(r.left() + 3, m + 1, r.width() - 6, 15), abajo)
    ancho = min(r.width() - 8, 6 + max(QFontMetricsF(_fuente(11)).horizontalAdvance(t) for t in (arriba, abajo)))
    p.setPen(QPen(TINTA, 1))
    p.drawLine(QPointF(r.center().x() - ancho / 2, m), QPointF(r.center().x() + ancho / 2, m))


def _par(t):
    return t if t.replace("_", "").replace(".", "").isalnum() else "(%s)" % t


def _s(t):
    """1 + s·T sin repetir el uno cuando T es un número"""
    return "1 + s" if t in ("1", "1.0") else "1 + s·" + _par(t)


def _por(k, t):
    return t if k in ("1", "1.0") else "%s·%s" % (_par(k), t)


def _puntos(texto):
    """Los puntos de la tabla si son números; si dependen de CON, una curva de muestra."""
    try:
        r = [(constante(x), constante(y)) for x, y in puntos(texto)]
    except ErrorExpresion:
        r = [(None, None)]
    return r if all(v is not None for xy in r for v in xy) else [(0, 0), (0.25, 0.12), (0.55, 0.62), (0.8, 0.9), (1, 1)]


NOTA = {"AMARILLO": QColor("#fff3a8"), "VERDE": QColor("#d8f0c8"), "CELESTE": QColor("#d3e9fa"), "ROSA": QColor("#fadbe3"), "GRIS": QColor("#e9ebee")}
DOBLEZ = 12


def _para_texto(r):
    return r.adjusted(8, 6, -8, -6)


def esquina(c):
    """Doblez de la nota: de ahí se agranda."""
    r = rect(c)
    return QRectF(r.right() - DOBLEZ, r.bottom() - DOBLEZ, DOBLEZ, DOBLEZ)


def _renglones(c):
    """Texto de la nota ya partido entre palabras (dentro de una sólo si no entra entera), y su alto."""
    t = QTextLayout(c.params["TEXTO"].replace("\n", "\u2028"), _fuente(12))
    opcion = QTextOption()
    opcion.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    t.setTextOption(opcion)
    ancho, y = _para_texto(rect(c)).width(), 0.0
    t.beginLayout()
    while (linea := t.createLine()).isValid():
        linea.setLineWidth(ancho)
        linea.setPosition(QPointF(0, y))
        y += linea.height()
    t.endLayout()
    return t, y


def alto_nota(c):
    """Alto, en pasos de grilla, que hace falta para que se vea todo el texto."""
    return int(-(-(_renglones(c)[1] + 12) // G))


def nota(p, c, elegido=False):
    r = rect(c)
    fondo = NOTA.get(c.params["COLOR"], NOTA["AMARILLO"])
    p.setPen(QPen(SELECCION if elegido else fondo.darker(125), 2 if elegido else 1))
    p.setBrush(fondo)
    p.drawPolygon(QPolygonF([r.topLeft(), r.topRight(), r.bottomRight() - QPointF(0, DOBLEZ), r.bottomRight() - QPointF(DOBLEZ, 0), r.bottomLeft()]))
    p.setBrush(fondo.darker(118))
    p.drawPolygon(QPolygonF([r.bottomRight() - QPointF(0, DOBLEZ), r.bottomRight() - QPointF(DOBLEZ, 0), r.bottomRight() - QPointF(DOBLEZ, DOBLEZ)]))
    p.save()
    p.setClipRect(r, Qt.IntersectClip)
    p.setPen(QColor("#33363b"))
    _renglones(c)[0].draw(p, _para_texto(r).topLeft())
    p.restore()


def componente(p, c, elegido=False, mal=False):
    if c.tipo == "NOTA":
        return nota(p, c, elegido)
    r = rect(c)
    q = c.params
    linea = QPen(SELECCION if elegido else MAL if mal else TINTA, 2 if elegido or mal else 1.4)
    p.setPen(linea)
    p.setBrush(COLOR[c.bloque.familia])

    def pt(x, y):
        a, b = girar(x, y, c.rot, c.espejo)
        return QPointF((c.x + a) * G, (c.y + b) * G)

    # patas hasta los puertos que no están sobre el borde
    for u in c.puertos():
        o = QPointF(u.x * G, u.y * G)
        if c.tipo != "ETIQUETA" and not r.adjusted(-0.5, -0.5, 0.5, 0.5).contains(o):
            p.drawLine(o, QPointF(min(max(o.x(), r.left()), r.right()), min(max(o.y(), r.top()), r.bottom())))
    t = c.tipo
    if t == "SUMADOR" and len(q["SIGNOS"]) <= 3:
        p.drawEllipse(r)
    elif t == "GANANCIA":
        p.drawPolygon(QPolygonF([pt(-3, -2.4), pt(3, 0), pt(-3, 2.4)]))
    elif t in ("ENTRADA", "REFERENCIA", "PUERTO_E"):
        p.drawPolygon(QPolygonF([pt(-4, -1), pt(3, -1), pt(4, 0), pt(3, 1), pt(-4, 1)]))
    elif t in ("SALIDA", "PUERTO_S"):
        p.drawPolygon(QPolygonF([pt(-4, -1), pt(3, -1), pt(4, 0), pt(3, 1), pt(-4, 1)]))
    elif t == "ETIQUETA":
        p.setPen(QPen(SELECCION if elegido else MAL if mal else TENUE, 1))
        p.setBrush(QColor("#fff8d6"))
        p.drawRoundedRect(r.adjusted(2, 0, 0, 0), 4, 4)
    elif t == "SCOPE":
        p.drawRoundedRect(r, 3, 3)
    elif c.definido:
        p.drawRect(r)
        p.setPen(QPen(linea.color(), 0.8))
        p.drawRect(r.adjusted(3, 3, -3, -3))
    else:
        p.drawRect(r)

    m, nombre = r.center(), c.id
    if t == "SUMADOR":
        for u, s in zip(c.puertos(), q["SIGNOS"]):
            o = QPointF(u.x * G, u.y * G)
            v = m + (o - m) * 0.55 if len(q["SIGNOS"]) <= 3 else QPointF(o.x() + (8 if o.x() < m.x() else -8), o.y())
            _texto(p, QRectF(v.x() - 7, v.y() - 8, 14, 16), "+" if s == "+" else "−", 13)
        if len(q["SIGNOS"]) > 3:
            _texto(p, r, "Σ", 16)
    elif t == "GANANCIA":
        o = pt(-1, 0)
        _texto(p, QRectF(o.x() - 20, o.y() - 8, 40, 16), q["K"], 11)
    elif t == "PRODUCTO":
        _texto(p, r, "×", 20)
    elif t == "COCIENTE":
        _texto(p, r, "E1 / E2", 12)
    elif t in ("ENTRADA", "SALIDA"):
        _texto(p, r.adjusted(2, 0, -4, 0), q["SENAL"], 12)
    elif t in ("PUERTO_E", "PUERTO_S"):
        _texto(p, r.adjusted(2, 0, -6, 0), c.id, 12)
        nombre = ""
    elif t in ("FORTRAN", "TIMER", "MENSAJE") or c.definido:
        for u in c.puertos():
            o = QPointF(u.x * G, u.y * G)
            if abs(o.x() - m.x()) > r.width() / 2 - 1:
                izq = o.x() < m.x()
                _texto(p, QRectF(o.x() + 7 if izq else o.x() - 47, o.y() - 7, 40, 14), u.nombre, 9, TENUE,
                       (Qt.AlignLeft if izq else Qt.AlignRight) | Qt.AlignVCenter, minimo=6)
        if t == "FORTRAN":
            _texto(p, r.adjusted(30, 0, -30, 0), "F90", 13)
        elif t == "MENSAJE":
            _texto(p, r.adjusted(34, 0, -4, 0), "MENSAJE", 11)
        elif t == "TIMER":
            _texto(p, r.adjusted(28, 2, -28, -r.height() / 2), "S/R" if q["TIPO"] == "PULSO" else q["TIPO"], 12)
            _texto(p, r.adjusted(28, r.height() / 2, -28, -2), q["PT"] + (" s" if q["PT"][:1].isdigit() else ""), 10, TENUE, minimo=6)
        else:
            _texto(p, QRectF(r.left() + 4, r.bottom() + 2, r.width() - 8, 13), t[1:], 10)
    elif t in ("A_ENTERO", "A_REAL"):
        _texto(p, r.adjusted(2, 0, -2, 0), "entero" if t == "A_ENTERO" else "real", 12)
    elif t == "REFERENCIA":
        _texto(p, r.adjusted(2, 0, -4, 0), "REF", 12)
    elif t == "ETIQUETA":
        _texto(p, r.adjusted(5, 0, -3, 0), q["NOMBRE"], 11)
        nombre = ""
    elif t == "CONSTANTE":
        _texto(p, r.adjusted(2, 0, -2, 0), q["VALOR"], 12)
    elif t == "INTEGRADOR":
        _fraccion(p, r, "1", "s" if q["T"] in ("1", "1.0") else "s·" + _par(q["T"]))
    elif t == "RETARDO":
        _fraccion(p, r, q["K"], _s(q["T"]))
    elif t == "ADELANTO":
        _fraccion(p, r, _por(q["K"], "(%s)" % _s(q["T1"])), _s(q["T2"]))
    elif t == "WASHOUT":
        _fraccion(p, r, _por(q["K"], "s"), _s(q["T"]))
    elif t == "PI":
        _texto(p, r.adjusted(3, 0, -3, 0), "%s + %s/s" % (q["KP"], _par(q["KI"])), 12)
    elif t == "PID":
        _texto(p, QRectF(r.left() + 3, m.y() - 16, r.width() - 6, 15), "%s + %s/s" % (q["KP"], _par(q["KI"])))
        _texto(p, QRectF(r.left() + 3, m.y() + 1, r.width() - 6, 15), "+ %s·s/(%s)" % (_par(q["KD"]), _s(q["TD"])))
    elif t in ("MAXIMO", "MINIMO"):
        _texto(p, r, "MÁX" if t == "MAXIMO" else "MÍN", 13)
    elif t in ("LIMITADOR", "BANDA"):
        k = 0.4 if t == "LIMITADOR" else 0.0
        curva = QPainterPath(m + QPointF(-20, 11 if t == "LIMITADOR" else 12))
        for x, y in ((-10, 11), (10, -11), (20, -11)) if k else ((-7, 0), (7, 0), (20, -12)):
            curva.lineTo(m + QPointF(x, y))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(TENUE, 0.6))
        p.drawLine(m + QPointF(-22, 0), m + QPointF(22, 0))
        p.drawLine(m + QPointF(0, -15), m + QPointF(0, 15))
        p.setPen(QPen(TINTA, 1.6))
        p.drawPath(curva)
    elif t in ("SATURACION", "TABLA"):
        if t == "TABLA":
            xy = _puntos(q["PUNTOS"])
        else:
            xy = [(x / 10, max(0.0, x / 10 - 0.35) ** 2) for x in range(11)]
        x0, x1, y0, y1 = (f(v[k] for v in xy) for k in (0, 1) for f in (min, max))
        z = QRectF(m.x() - 28, m.y() - 13, 56, 26)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(TENUE, 0.6))
        p.drawPolyline(QPolygonF([z.topLeft(), z.bottomLeft(), z.bottomRight()]))
        p.setPen(QPen(TINTA, 1.6))
        pts = [QPointF(z.left() + z.width() * (x - x0) / ((x1 - x0) or 1), z.bottom() - z.height() * (y - y0) / ((y1 - y0) or 1))
               for x, y in xy]
        p.drawPolyline(QPolygonF(pts))
        if t == "TABLA":
            p.setBrush(TINTA)
            for o in pts:
                p.drawEllipse(o, 1.4, 1.4)
        else:
            _texto(p, QRectF(z.left() + 2, z.top() - 3, 40, 14), "E·SE" if q["SALE"] == "E*SE" else "SE", 10)
    elif t == "SELECTOR":
        for u in c.puertos()[:2]:
            o = QPointF(u.x * G, u.y * G)
            v = o + QPointF(9 if o.x() < m.x() else -9 if o.x() > m.x() else 0, 9 if o.y() < r.top() + 1 else 0)
            _texto(p, QRectF(v.x() - 9, v.y() - 7, 18, 14), "=0" if u.nombre == "E1" else "≠0", 9, TENUE)
        _texto(p, QRectF(r.left() + 3, r.bottom() + 1, r.width() - 6, 12), q["ICON"] or "ICON ?", 10,
               TENUE if q["ICON"] else MAL)
        p.setPen(QPen(TINTA, 1.6))
        p.drawLine(m + QPointF(-6, 5), m + QPointF(8, -4))
    elif t == "SCOPE":
        onda = QPainterPath(QPointF(r.left() + 6, m.y()))
        a = r.width() - 12
        onda.cubicTo(r.left() + 6 + a * 0.3, m.y() - 18, r.left() + 6 + a * 0.7, m.y() + 18, r.right() - 6, m.y())
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#2e7d32"), 1.6))
        p.drawPath(onda)

    if t == "LIMITADOR" or c.limitado:
        # topes: arriba a la salida el superior, abajo a la entrada el inferior
        _texto(p, QRectF(r.right() - 34, r.top() - 14, 52, 12), q["VMAX"], 9, TENUE, Qt.AlignHCenter | Qt.AlignVCenter)
        _texto(p, QRectF(r.left() - 18, r.bottom() + 2, 52, 12), q["VMIN"], 9, TENUE, Qt.AlignHCenter | Qt.AlignVCenter)
        if t != "LIMITADOR":
            p.setPen(QPen(TINTA, 1.2))
            p.drawPolyline(QPolygonF([QPointF(r.right() - 12, r.top()), QPointF(r.right() - 7, r.top() - 5),
                                      QPointF(r.right() + 3, r.top() - 5)]))
            p.drawPolyline(QPolygonF([QPointF(r.left() + 12, r.bottom()), QPointF(r.left() + 7, r.bottom() + 5),
                                      QPointF(r.left() - 3, r.bottom() + 5)]))
        _texto(p, QRectF(r.right() - 116, r.top() - 14, 80, 12), nombre, 9, TENUE, Qt.AlignRight | Qt.AlignVCenter)
    elif nombre and t == "SUMADOR":
        # arriba a la derecha: el lado de arriba puede tener una entrada
        _texto(p, QRectF(r.right() - 4, r.top() - 12, 50, 12), nombre, 9, TENUE, Qt.AlignLeft | Qt.AlignVCenter)
    elif nombre:
        _texto(p, QRectF(r.center().x() - 55, r.top() - 14, 110, 12), nombre, 9, TENUE)


def puerto(p, u, conectado):
    o = QPointF(u.x * G, u.y * G)
    if conectado:
        return
    p.setPen(QPen(MAL if u.sentido != "S" else TENUE, 1.2))
    p.setBrush(RELLENO)
    p.drawEllipse(o, 2.6, 2.6)


def flecha(p, u, c, color):
    """Punta de flecha en una entrada, apuntando al centro del componente."""
    if u.sentido != "E" or c.tipo == "SCOPE":
        return
    dx = dy = 0
    r = rect(c)
    x, y = u.x * G, u.y * G
    if abs(x - r.center().x()) / max(r.width(), 1) >= abs(y - r.center().y()) / max(r.height(), 1):
        dx = 1 if x < r.center().x() else -1
    else:
        dy = 1 if y < r.center().y() else -1
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x - 6 * dx - 3 * dy, y - 6 * dy - 3 * dx),
                             QPointF(x - 6 * dx + 3 * dy, y - 6 * dy + 3 * dx)]))


def cable(p, puntos, elegido=False, provisorio=False, color=CABLE):
    p.setPen(QPen(SELECCION if elegido or provisorio else color, 2.2 if elegido else 1.4,
                  Qt.DashLine if provisorio else Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(QPolygonF([QPointF(x * G, y * G) for x, y in puntos]))


def nodo(p, xy):
    p.setPen(Qt.NoPen)
    p.setBrush(CABLE)
    p.drawEllipse(QPointF(xy[0] * G, xy[1] * G), 3, 3)


def diagrama(p, doc, redes, elegidos=(), con_error=()):
    for n, ids in doc.grupos.items():
        r = limites(doc, ids)
        if not r.isEmpty():
            r.adjust(-6, -18, 6, 6)
            p.setPen(QPen(SELECCION if set(ids) <= set(elegidos) else QColor("#9aa7b8"), 1, Qt.DashLine))
            p.setBrush(QColor(238, 243, 251, 90))
            p.drawRoundedRect(r, 6, 6)
            _texto(p, QRectF(r.left() + 8, r.top() + 2, max(r.width() - 16, 20), 14), n, 11, TENUE, Qt.AlignLeft | Qt.AlignVCenter)
    for i, c in doc.componentes.items():
        if c.tipo == "NOTA":               # detrás de los cables y los bloques
            nota(p, c, i in elegidos)
    lleva = tipos(doc, redes)
    color = lambda r: TIPO.get(lleva.get(r), CABLE)
    for i, c in doc.cables.items():
        cable(p, c.puntos, i in elegidos, color=color(redes.red_cable[i]))
    for xy in redes.nodos:
        nodo(p, xy)
    for i, c in doc.componentes.items():
        if c.tipo == "NOTA":
            continue
        componente(p, c, i in elegidos, i in con_error)
        for u in c.puertos():
            r = redes.red_de[(i, u.nombre)]
            hay = bool(redes.emisores[r]) if u.sentido == "E" else bool(redes.receptores[r])
            if hay:
                flecha(p, u, c, color(r))
            puerto(p, u, hay or u.sentido == "N")
        if c.tipo == "FORTRAN" and c.params["PASO"].strip():
            donde = c.params["DONDE"]
            if donde == "AUTO":            # adentro de un bloque depende del modelo que lo use
                donde = "" if doc.es_bloque else "TENTRY" if doc.modo == "rele" else "MODE3"
            r = rect(c)
            _texto(p, QRectF(r.left() - 30, r.bottom() + 3, r.width() + 60, 13), "actúa en " + {
                "TENTRY": "T-ENTRY", "MODE2": "MODE 2", "MODE3": "MODE 3"}.get(donde, "MODE 3 o T-ENTRY"), 10, TENUE)


def limites(doc, ids=None):
    r = QRectF()
    for c in doc.componentes.values():
        if ids is None or c.id in ids:
            r = r.united(zona(c))
    for c in doc.cables.values():
        if ids is not None and c.id not in ids:
            continue
        for x, y in c.puntos:
            r = r.united(QRectF(x * G - 5, y * G - 5, 10, 10))
    return r
