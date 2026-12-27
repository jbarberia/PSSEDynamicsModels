"""Documento de un modelo: componentes, cables y planilla. Es la única fuente de datos del editor."""
import json
import os
import re
from collections import OrderedDict
from dataclasses import asdict, dataclass, field

from ..catalogo import BLOQUES, CLASES, Puerto
from .expresiones import nombres_param, renombrar

FORMATO = 2
NOMBRE = re.compile(r"[A-Z][A-Z0-9_]*\Z")


def girar(x, y, rot, espejo=False):
    if espejo:
        x = -x
    for _ in range(rot % 4):
        x, y = -y, x
    return x, y


@dataclass
class Componente:
    id: str
    tipo: str
    x: int = 0
    y: int = 0
    rot: int = 0
    espejo: bool = False
    params: dict = field(default_factory=dict)

    @property
    def bloque(self):
        return BLOQUES[self.tipo]

    def puertos(self):
        """Puertos con su posición en el lienzo."""
        r = []
        for p in self.bloque.puertos(self.params):
            dx, dy = girar(p.x, p.y, self.rot, self.espejo)
            r.append(Puerto(p.nombre, p.sentido, self.x + dx, self.y + dy))
        return r

    @property
    def limitado(self):
        return self.bloque.limitable and self.params.get("LIMITES") == "SI"


@dataclass
class Cable:
    id: str
    puntos: list


@dataclass
class FilaCon:
    nombre: str
    valor: str = "0.0"
    unidad: str = ""
    descripcion: str = ""


@dataclass
class FilaIcon:
    nombre: str
    valor: str = "0"
    descripcion: str = ""


class Documento:
    def __init__(self, nombre="MODELO", clase="EXC"):
        self.nombre, self.clase = nombre, clase
        self.descripcion = ""
        self.psse = 36
        self.barra, self.maquina = "1", "1"       # sólo para el registro de ejemplo del .dyr
        self.componentes = OrderedDict()
        self.cables = OrderedDict()
        self.con, self.icon = [], []
        self.grupos = OrderedDict()               # nombre -> ids de componentes y cables
        self.orden_var = []                       # nombres de scopes y referencias, en el orden de las VAR

    # ---- edición -----------------------------------------------------------------------------------------------------
    def nombre_libre(self, base):
        base = re.sub(r"\d+\Z", "", base) or "X"
        n = 1
        while "%s%d" % (base, n) in self.componentes:
            n += 1
        return "%s%d" % (base, n)

    def agregar(self, tipo, x=0, y=0, id=None, rot=0, espejo=False, **params):
        id = id or self.nombre_libre({"RETARDO": "LAG", "ADELANTO": "LDLG", "INTEGRADOR": "INT", "SUMADOR": "SUM",
                                      "GANANCIA": "GAN", "REFERENCIA": "REF", "CONSTANTE": "CTE", "SATURACION": "SAT"}.get(tipo, tipo))
        if id in self.componentes:
            raise ValueError("Ya existe un componente «%s»" % id)
        p = BLOQUES[tipo].defectos()
        for k, v in params.items():
            if k not in p:
                raise ValueError("%s no tiene el parámetro %s" % (tipo, k))
            p[k] = str(v)
        c = self.componentes[id] = Componente(id, tipo, int(x), int(y), rot % 4, bool(espejo), dict(p))
        self.ordenar_var()
        return c

    def conectar(self, *puntos):
        """Agrega un cable ortogonal; los tramos inclinados se quiebran en horizontal y vertical."""
        pts = simplificar(ortogonal([(int(x), int(y)) for x, y in puntos]))
        if len(pts) < 2:
            return None
        n = 1
        while "C%d" % n in self.cables:
            n += 1
        c = self.cables["C%d" % n] = Cable("C%d" % n, pts)
        return c

    def borrar(self, ids):
        for i in ids:
            self.componentes.pop(i, None)
            self.cables.pop(i, None)
        self._limpiar_grupos()
        self.ordenar_var()

    # ---- grupos ------------------------------------------------------------------------------------------------------
    def _limpiar_grupos(self):
        for n in list(self.grupos):
            self.grupos[n] = [i for i in self.grupos[n] if i in self.componentes or i in self.cables]
            if len(self.grupos[n]) < 2:
                del self.grupos[n]

    def grupo_libre(self, base="Grupo"):
        n, k = base, 1
        while n in self.grupos or n == "Grupo":
            n = "%s %d" % (base, k)
            k += 1
        return n

    def agrupar(self, ids, nombre):
        """Un elemento está en un solo grupo: al agrupar de nuevo, deja el anterior."""
        ids = [i for i in list(self.componentes) + list(self.cables) if i in ids]
        for n in self.grupos:
            self.grupos[n] = [i for i in self.grupos[n] if i not in ids]
        self._limpiar_grupos()
        self.grupos[nombre if nombre not in self.grupos else self.grupo_libre(nombre)] = ids

    def desagrupar(self, ids):
        fuera = [n for n, g in self.grupos.items() if set(g) & set(ids)]
        for n in fuera:
            del self.grupos[n]
        return bool(fuera)

    def con_grupo(self, ids):
        return set(ids).union(*(g for g in self.grupos.values() if set(g) & set(ids)))

    def renombrar_componente(self, viejo, nuevo):
        nuevo = nuevo.strip().upper()
        if nuevo == viejo:
            return
        if not NOMBRE.match(nuevo) or len(nuevo) > 20:
            raise ValueError("Nombre no válido: letras, números y _, hasta 20, empezando con letra")
        if nuevo in self.componentes:
            raise ValueError("Ya existe un componente «%s»" % nuevo)
        self.componentes = OrderedDict((nuevo if k == viejo else k, c) for k, c in self.componentes.items())
        self.componentes[nuevo].id = nuevo
        self.orden_var = [nuevo if v == viejo else v for v in self.orden_var]
        for g in self.grupos.values():
            g[:] = [nuevo if i == viejo else i for i in g]

    def renombrar_fila(self, fila, nuevo):
        """Cambia el nombre de un CON o ICON en la planilla y en todos los bloques que lo usan."""
        nuevo = nuevo.strip().upper()
        viejo = fila.nombre
        if nuevo == viejo:
            return
        if not NOMBRE.match(nuevo):
            raise ValueError("Nombre no válido: letras, números y _, empezando con letra")
        if any(f.nombre == nuevo for f in self.con + self.icon):
            raise ValueError("Ya existe «%s» en la planilla" % nuevo)
        fila.nombre = nuevo
        for c in self.componentes.values():
            for p in c.bloque.parametros:
                if viejo and p.clase in ("expresion", "puntos", "icon"):
                    c.params[p.nombre] = renombrar(c.params[p.nombre], viejo, nuevo)

    def ordenar_var(self):
        hay = [c.id for c in self.componentes.values() if c.tipo in ("SCOPE", "REFERENCIA")]
        self.orden_var = [v for v in self.orden_var if v in hay]
        self.orden_var += [v for v in hay if v not in self.orden_var]

    def mover(self, ids, dx, dy):
        """Desplaza lo seleccionado. Los cables que quedan afuera siguen al puerto o al cable que tocaban."""
        from .redes import en_cable, en_tramo
        ids = set(ids)
        fijos, moviles = set(), set()
        for c in self.componentes.values():
            (moviles if c.id in ids else fijos).update((p.x, p.y) for p in c.puertos())
        enteros = [Cable(i, list(c.puntos)) for i, c in self.cables.items() if i in ids]
        antes = {i: list(c.puntos) for i, c in self.cables.items()}

        def sigue(p):
            return p not in fijos and (p in moviles or any(en_cable(p, c) for c in enteros))
        for i, c in self.cables.items():
            if i in ids:
                c.puntos = [(x + dx, y + dy) for x, y in c.puntos]
                continue
            a, b = sigue(c.puntos[0]), sigue(c.puntos[-1])
            if a and b:
                c.puntos = [(x + dx, y + dy) for x, y in c.puntos]
            elif a or b:
                pts = c.puntos if a else c.puntos[::-1]
                otros = [q for j, r in antes.items() if j != i for q in (r[0], r[-1])] + list(fijos)
                libre = not any(q not in (pts[0], pts[-1]) and en_tramo(q, pts[0], pts[1]) for q in otros)
                pts = _estirar(pts, dx, dy, libre)
                c.puntos = pts if a else pts[::-1]
        for i in ids:
            if i in self.componentes:
                self.componentes[i].x += dx
                self.componentes[i].y += dy

    # ---- numeración --------------------------------------------------------------------------------------------------
    def estados(self):
        """[(id, posición en el bloque, descripción)] en orden de STATE."""
        return [(c.id, i, d) for c in self.componentes.values() for i, d in enumerate(c.bloque.estados)]

    @property
    def ic(self):
        return CLASES[self.clase].ic

    # ---- copiar y pegar ----------------------------------------------------------------------------------------------
    def copiar(self, ids):
        ids = set(ids)
        usados = {n for i in ids if i in self.componentes for p in self.componentes[i].bloque.parametros
                  for n in nombres_param(p, self.componentes[i].params[p.nombre])}
        return {"grupos": {n: g for n, g in self.grupos.items() if set(g) <= ids},
                "con": [asdict(f) for f in self.con if f.nombre in usados],
                "icon": [asdict(f) for f in self.icon if f.nombre in usados],
                "componentes": [asdict(c) for i, c in self.componentes.items() if i in ids],
                "cables": [asdict(c) for i, c in self.cables.items() if i in ids]}

    def pegar(self, datos, dx=0, dy=0):
        """Pega con nombres nuevos si hacen falta y trae los CON e ICON que falten. Devuelve los ids creados."""
        creados, nuevo, hay = [], {}, {f.nombre for f in self.con + self.icon}
        self.con += [FilaCon(**f) for f in datos["con"] if f["nombre"] not in hay]
        self.icon += [FilaIcon(**f) for f in datos["icon"] if f["nombre"] not in hay]
        for d in datos["componentes"]:
            id = d["id"] if d["id"] not in self.componentes else self.nombre_libre(d["id"])
            self.agregar(d["tipo"], d["x"] + dx, d["y"] + dy, id, d["rot"], d["espejo"], **d["params"])
            creados.append(id)
            nuevo[d["id"]] = id
        for d in datos["cables"]:
            c = self.conectar(*[(x + dx, y + dy) for x, y in d["puntos"]])
            if c:
                creados.append(c.id)
                nuevo[d["id"]] = c.id
        for n, g in datos["grupos"].items():
            self.agrupar({nuevo[i] for i in g if i in nuevo}, n)
        return creados

    # ---- archivo -----------------------------------------------------------------------------------------------------
    def a_dict(self):
        return {"formato": FORMATO, "nombre": self.nombre, "clase": self.clase, "descripcion": self.descripcion,
                "psse": self.psse, "barra": self.barra, "maquina": self.maquina,
                "componentes": [asdict(c) for c in self.componentes.values()],
                "cables": [{"id": c.id, "puntos": [list(p) for p in c.puntos]} for c in self.cables.values()],
                "con": [asdict(f) for f in self.con], "icon": [asdict(f) for f in self.icon],
                "grupos": {n: list(g) for n, g in self.grupos.items()}, "orden_var": list(self.orden_var)}

    @classmethod
    def de_dict(cls, d):
        if not isinstance(d, dict) or d.get("formato") != FORMATO:
            raise ValueError("El archivo no es un modelo de esta versión del editor")
        o = cls(d["nombre"], d["clase"])
        o.descripcion, o.barra, o.maquina = d["descripcion"], d["barra"], d["maquina"]
        o.psse = d["psse"]
        o.orden_var = list(d["orden_var"])
        for c in d["componentes"]:
            p = BLOQUES[c["tipo"]].defectos()
            p.update(c["params"])
            o.componentes[c["id"]] = Componente(**dict(c, params=dict(p)))
        for c in d["cables"]:
            o.cables[c["id"]] = Cable(c["id"], [tuple(p) for p in c["puntos"]])
        o.con = [FilaCon(**f) for f in d["con"]]
        o.icon = [FilaIcon(**f) for f in d["icon"]]
        o.grupos = OrderedDict((n, list(g)) for n, g in d["grupos"].items())
        o._limpiar_grupos()
        o.ordenar_var()
        return o

    def guardar(self, ruta):
        temporal = ruta + ".tmp"
        with open(temporal, "w", encoding="utf-8") as f:
            json.dump(self.a_dict(), f, ensure_ascii=False, indent=1)
        os.replace(temporal, ruta)

    @classmethod
    def abrir(cls, ruta):
        with open(ruta, encoding="utf-8") as f:
            return cls.de_dict(json.load(f))


def ortogonal(pts):
    r = pts[:1]
    for x, y in pts[1:]:
        x0, y0 = r[-1]
        if x != x0 and y != y0:
            r.append((x, y0))
        r.append((x, y))
    return r


def simplificar(pts):
    """Quita puntos repetidos y vértices que siguen derecho."""
    r = []
    for p in pts:
        if r and p == r[-1]:
            continue
        if len(r) > 1 and _derecho(r[-2], r[-1], p):
            r[-1] = p
        else:
            r.append(p)
    return r


def _derecho(a, b, c):
    if a[0] == b[0] == c[0]:
        return (b[1] - a[1]) * (c[1] - b[1]) > 0
    if a[1] == b[1] == c[1]:
        return (b[0] - a[0]) * (c[0] - b[0]) > 0
    return False


def _estirar(pts, dx, dy, libre):
    """Mueve la primera punta dejando fija la última. Si el primer tramo tiene derivaciones (no libre) se lo respeta."""
    (x0, y0), (x1, y1) = pts[0], pts[1]
    n = (x0 + dx, y0 + dy)
    horizontal = y0 == y1
    if not libre:
        r = [n, (n[0], y1) if horizontal else (x1, n[1])] + pts[1:]
    elif len(pts) > 2:
        r = [n, (x1, n[1]) if horizontal else (n[0], y1)] + pts[2:]
    elif horizontal:
        m = (n[0] + x1) // 2
        r = [n, (m, n[1]), (m, y1), (x1, y1)]
    else:
        m = (n[1] + y1) // 2
        r = [n, (n[0], m), (x1, m), (x1, y1)]
    r = simplificar(ortogonal(r))
    return r if len(r) > 1 else [n, n]
