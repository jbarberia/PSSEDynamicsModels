"""Convierte componentes elegidos en un bloque del usuario, con sus puertos, sus parámetros y los cables rehechos."""
from .documento import NOMBRE, Documento, FilaCon, FilaIcon
from .expresiones import nombres_param
from .redes import Redes, en_tramo


def convertir(doc, ids, nombre, descripcion=""):
    """Reemplaza lo elegido por un bloque nuevo y devuelve su componente."""
    nombre = nombre.strip().upper()
    if not NOMBRE.match(nombre) or len(nombre) > 16:
        raise ValueError("Nombre no válido: letras, números y _, hasta 16, empezando con letra")
    if nombre in doc.bloques:
        raise ValueError("Ya existe un bloque «%s»" % nombre)
    comps = [i for i in doc.componentes if i in ids]
    if all(doc.componentes[i].tipo == "NOTA" for i in comps):
        raise ValueError("Elegir al menos un componente")
    if any(doc.componentes[i].tipo in ("PUERTO_E", "PUERTO_S") for i in comps):
        raise ValueError("Las entradas y salidas de bloque no se pueden incluir")
    redes = Redes(doc)
    ya_sueltas = {xy for _, xy in redes.sueltas}
    borde, propias = {}, set()                      # red -> sentido ; redes que quedan enteras adentro
    for r in redes.emisores:
        puertos = [k for k, x in redes.red_de.items() if x == r]
        dentro = [k for k in puertos if k[0] in comps]
        if dentro and len(dentro) == len(puertos):
            propias.add(r)
        elif dentro:
            borde[r] = "S" if any(k[0] in comps for k in redes.emisores[r]) else "E"
    pines = {(p.x, p.y) for i in comps for p in doc.componentes[i].puertos()}
    adentro = [i for i, r in redes.red_cable.items() if r in propias or (r in borde and (
        i in ids or {doc.cables[i].puntos[0], doc.cables[i].puntos[-1]} <= pines))]

    # el interior
    sub = Documento(nombre, "BLOQUE")
    sub.descripcion = descripcion
    sub.compartir(doc.bloques)
    usados = set()
    for i in comps:
        c = doc.componentes[i]
        sub.agregar(c.tipo, c.x, c.y, i, c.rot, c.espejo, **c.params)
        for p in c.bloque.parametros:
            usados |= nombres_param(p, c.params[p.nombre])
    for i in adentro:
        sub.conectar(*doc.cables[i].puntos)
    sub.con = [FilaCon(f.nombre, f.valor, f.unidad, f.descripcion) for f in doc.con if f.nombre in usados]
    sub.icon = [FilaIcon(f.nombre, f.valor, f.descripcion) for f in doc.icon if f.nombre in usados]
    xs = [p.x for i in comps for p in doc.componentes[i].puertos()] + [x for c in sub.cables.values() for x, _ in c.puntos]
    x0, x1 = min(xs), max(xs)
    puerto = {}
    islas = {r: _islas(sub, [k for k, x in redes.red_de.items() if x == r and k[0] in comps],
                       [doc.cables[i].puntos for i in adentro if redes.red_cable[i] == r]) for r in borde}
    ocupados = {"E": set(), "S": set()}
    for r, s in sorted(borde.items(), key=lambda q: min(y for _, y in islas[q[0]])):
        y = islas[r][0][1]
        while any(abs(y - o) < 4 for o in ocupados[s]):
            y += 1
        ocupados[s].add(y)
        fuera = redes.emisor[r][0] if s == "E" and redes.emisor[r] else None
        id = sub.nombre_libre("SAL" if s == "S" else "ENT")
        if fuera and fuera not in sub.componentes:
            id = fuera
        c = sub.agregar("PUERTO_" + s, x0 - 12 if s == "E" else x1 + 12, y, id)
        puerto[r] = c.id
    for r in borde:
        for q in islas[r]:
            u, = sub.componentes[puerto[r]].puertos()
            unir(sub, (u.x, u.y), q)

    # lo de afuera
    quedan = {r: [k for k, x in redes.red_de.items() if x == r and k[0] not in comps] for r in borde}
    cables = {r: [doc.cables[i].puntos for i, x in redes.red_cable.items() if x == r and i not in adentro] for r in borde}
    ys = [doc.componentes[i].y for i in comps]
    espejados = sum(doc.componentes[i].espejo for i in comps)
    orden = list(doc.orden_var)
    doc.bloques[nombre] = sub.a_dict()
    grupos = {n: list(g) for n, g in doc.grupos.items()}
    doc.borrar(set(comps) | set(adentro))
    b = doc.agregar("#" + nombre, (x0 + x1) // 2, (min(ys) + max(ys)) // 2, espejo=2 * espejados > len(comps),
                    **{f.nombre: f.nombre for f in sub.con + sub.icon})
    _despejar(doc, b)
    for n, g in grupos.items():                     # el bloque ocupa en los grupos el lugar de lo que reemplaza
        if set(g) & set(comps):
            queda = [i for i in g if i in doc.componentes or i in doc.cables] + [b.id]
            if len(queda) > 1:
                doc.grupos[n] = queda
    pin = {p.nombre: (p.x, p.y) for p in b.puertos()}
    for r in borde:
        for q in _islas(doc, quedan[r], cables[r]):
            unir(doc, pin[puerto[r]], q)
    _sin_retomar(doc)
    _podar(doc, ya_sueltas)
    doc.orden_var = ["%s_%s" % (b.id, v) if v.split(".")[0] in comps or any(v.startswith(i + "_") for i in comps) else v for v in orden]
    doc.ordenar_var()
    return b


def _conexiones(doc):
    """Qué puertos están unidos entre sí."""
    r = {}
    for k, n in Redes(doc).red_de.items():
        r.setdefault(n, set()).add(k)
    return {frozenset(x) for x in r.values()}


def _sin_retomar(doc):
    """El cable nuevo que llega a una punta por encima del viejo se corta donde se encuentran."""
    puertos = {(p.x, p.y) for c in doc.componentes.values() for p in c.puertos()}
    puntas = {}
    for i, c in doc.cables.items():
        for k in (0, -1):
            puntas.setdefault(c.puntos[k], []).append((i, k))
    for xy, js in puntas.items():
        if xy in puertos or len(js) != 2 or js[0][0] == js[1][0]:
            continue
        ps = sorted((doc.cables[i].puntos[::1 if k == 0 else -1] for i, k in js), key=lambda q: abs(q[1][0] - xy[0]) + abs(q[1][1] - xy[1]))
        if len(ps[0]) > 2 and en_tramo(ps[0][1], *ps[1][:2]):
            i = next(i for i, _ in js if doc.cables[i].puntos in (ps[0], ps[0][::-1]))
            antes, uso = doc.cables[i].puntos, _conexiones(doc)
            doc.cables[i].puntos = list(ps[0][1:])
            if _conexiones(doc) != uso:             # en la esquina había otro cable
                doc.cables[i].puntos = antes


def _podar(doc, menos):
    """Saca los pedazos de cable que iban a lo que se reemplazó. No toca las puntas que ya estaban sueltas antes."""
    while True:
        i, xy = next(((i, xy) for i, xy in Redes(doc).sueltas if xy not in menos), (None, None))
        if i is None:
            return
        pts = list(doc.cables[i].puntos)
        toca = {(p.x, p.y) for c in doc.componentes.values() for p in c.puertos()}
        toca |= {q for j, c in doc.cables.items() if j != i for q in (c.puntos[0], c.puntos[-1])}
        if pts[0] != xy:
            pts.reverse()
        while len(pts) > 1:
            en = [q for q in toca if en_tramo(q, pts[0], pts[1])]
            if en:                                  # se corta en el primer punto donde se conecta algo
                pts[0] = min(en, key=lambda q: abs(q[0] - pts[0][0]) + abs(q[1] - pts[0][1]))
                break
            del pts[0]
        if len(pts) > 1 and pts[0] != pts[-1]:
            doc.cables[i].puntos = pts
        else:
            del doc.cables[i]


def _despejar(doc, b):
    """Corre el bloque hasta que ninguno de sus puertos toque algo por casualidad."""
    x, y = b.x, b.y
    for d in sorted(((i, j) for i in range(-8, 9) for j in range(-8, 9)), key=lambda q: abs(q[0]) + abs(q[1])):
        b.x, b.y = x + d[0], y + d[1]
        r = Redes(doc)
        mias = [r.red_de[(b.id, p.nombre)] for p in b.puertos()]
        if len(set(mias)) == len(mias) and not any(k[0] != b.id and n in mias for k, n in r.red_de.items()) \
                and not set(r.red_cable.values()) & set(mias):
            return
    b.x, b.y = x, y


def _islas(doc, puertos, cables):
    """Un punto por cada parte de la red que quedó separada: mejor una punta de cable en el aire que un puerto."""
    redes = Redes(doc)
    por_punto = {(p.x, p.y): (c.id, p.nombre) for c in doc.componentes.values() for p in c.puertos()}
    sueltas = {xy for _, xy in redes.sueltas}
    r = {}
    for pts in cables:
        n = next(redes.red_cable[i] for i, c in doc.cables.items() if c.puntos == pts)
        for xy in (pts[0], pts[-1]):
            if xy in sueltas:
                r[n] = xy
        r.setdefault(n, pts[0])
    xy_de = {k: xy for xy, k in por_punto.items()}
    for c in doc.componentes.values():
        for p in c.puertos():
            xy_de[(c.id, p.nombre)] = (p.x, p.y)
    for k in puertos:
        r.setdefault(redes.red_de[k], xy_de[k])
    return sorted(r.values(), key=lambda q: (q[1], q[0]))


def _particion(doc):
    r = Redes(doc)
    return dict(list(r.red_de.items()) + [(("cable", i), n) for i, n in r.red_cable.items()])


def _red_en(doc, part, xy):
    for c in doc.componentes.values():
        for p in c.puertos():
            if (p.x, p.y) == xy:
                return part[(c.id, p.nombre)]
    return next(part[("cable", i)] for i, c in doc.cables.items() if xy in (c.puntos[0], c.puntos[-1]))


def _caminos(a, b, doc):
    (x0, y0), (x1, y1) = a, b
    if x0 == x1 or y0 == y1:
        yield [a, b]
    m = (x0 + x1) // 2
    entre = [x for x in range(min(x0, x1) + 1, max(x0, x1))]
    for x in sorted(entre, key=lambda x: abs(x - m)):
        yield [a, (x, y0), (x, y1), b]
    yield [a, (x1, y0), b]
    yield [a, (x0, y1), b]
    ys = [c.y for c in doc.componentes.values()] + [y0, y1]
    for d in (6, 8, 10, 12):
        for y in (max(ys) + d, min(ys) - d):
            for p in ((2, -2), (-2, 2), (2, 2), (-2, -2), (3, -3), (-3, 3), (3, 3), (-3, -3)):
                yield [a, (x0 + p[0], y0), (x0 + p[0], y), (x1 + p[1], y), (x1 + p[1], y1), b]


def _tapa(doc, pts):
    """True si el cable pasa por encima de algún componente."""
    for c in doc.componentes.values():
        w, h = c.bloque.medidas(c.params)
        if c.rot % 2:
            w, h = h, w
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            if min(xa, xb) < c.x + w / 2 and max(xa, xb) > c.x - w / 2 and min(ya, yb) < c.y + h / 2 and max(ya, yb) > c.y - h / 2:
                return True
    return False


def unir(doc, a, b):
    """Cable de a hasta b que no toque nada más. Si no hay lugar, los une con dos etiquetas."""
    antes = _particion(doc)
    ra, rb = _red_en(doc, antes, a), _red_en(doc, antes, b)
    if ra == rb:
        return
    espero = {k: ra if r == rb else r for k, r in antes.items()}
    for tapando in (False, True):
        for pts in _caminos(a, b, doc):
            if _tapa(doc, pts) != tapando:
                continue
            c = doc.conectar(*pts)
            if c:
                ahora = _particion(doc)
                pares = {(r, ahora[k]) for k, r in espero.items()}
                if len(pares) == len({x for x, _ in pares}) == len({y for _, y in pares}):
                    return
                del doc.cables[c.id]
    n = 1
    usados = {c.params["NOMBRE"].upper() for c in doc.componentes.values() if c.tipo == "ETIQUETA"}
    while "N%d" % n in usados:
        n += 1
    for x, y in (a, b):
        doc.agregar("ETIQUETA", x, y, NOMBRE="N%d" % n)
