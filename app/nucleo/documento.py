"""Documento de un modelo: componentes, cables y planilla. Es la única fuente de datos del editor."""
import json
import os
import re
from collections import OrderedDict
from dataclasses import asdict, dataclass, field

from ..catalogo import BLOQUES, CAMPOS, CLASES, EQUIPOS, TIMERS, Puerto, de_clase, definido, lista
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
        return self.definiciones.bloque(self.tipo[1:]) if self.definido else BLOQUES[self.tipo]

    @property
    def definido(self):
        """Los bloques del usuario tienen de tipo «#NOMBRE»."""
        return self.tipo.startswith("#")

    def puertos(self):
        """Puertos con su posición en el lienzo."""
        r = []
        for p in self.bloque.puertos(self.params):
            dx, dy = girar(p.x, p.y, self.rot, self.espejo)
            r.append(Puerto(p.nombre, p.sentido, self.x + dx, self.y + dy))
        return r

    definiciones = None        # las del documento al que pertenece; no se guarda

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


class Definiciones(OrderedDict):
    """Interiores de los bloques del usuario. No se modifican en el lugar: se reemplazan enteros."""

    def __setitem__(self, n, d):
        self.__dict__.setdefault("cache", {}).pop(n, None)
        super().__setitem__(n, d)

    def bloque(self, n):
        cache = self.__dict__.setdefault("cache", {})
        if n not in self:
            return definido(n, {"componentes": [], "con": [], "icon": [], "descripcion": ""})
        if n not in cache:
            cache[n] = definido(n, self[n]), None
        return cache[n][0]

    def interior(self, n):
        b, doc = self.bloque(n), self.cache[n][1]
        if doc is None:
            doc = Documento.de_dict(self[n])
            doc.compartir(self)
            self.cache[n] = b, doc
        return doc

    def clear(self):
        self.__dict__["cache"] = {}
        super().clear()


class Documento:
    def __init__(self, nombre="MODELO", clase="EXC"):
        self.nombre, self.clase = nombre, clase
        self.descripcion = ""
        self.psse = 36
        self.lugar = {k: c.defecto for k, c in CAMPOS.items()}        # a qué equipo se conecta, en el registro .dyr
        self.componentes = OrderedDict()
        self.cables = OrderedDict()
        self.con, self.icon = [], []
        self.grupos = OrderedDict()               # nombre -> ids de componentes y cables
        self.orden_var = []                       # scopes, referencias y memorias de Fortran, en el orden de las VAR
        self.bloques = Definiciones()             # bloques del usuario: nombre -> interior, como lo da a_dict()

    @property
    def es_bloque(self):
        return self.clase == "BLOQUE"

    def _nuevo(self, *a):
        c = Componente(*a)
        c.definiciones = self.bloques
        return c

    def compartir(self, bloques):
        """El interior de un bloque usa las definiciones del modelo que lo contiene."""
        self.bloques = bloques
        for c in self.componentes.values():
            c.definiciones = bloques

    # ---- edición -----------------------------------------------------------------------------------------------------
    def nombre_libre(self, base):
        base = re.sub(r"\d+\Z", "", base) or "X"
        n = 1
        while "%s%d" % (base, n) in self.componentes:
            n += 1
        return "%s%d" % (base, n)

    def agregar(self, tipo, x=0, y=0, id=None, rot=0, espejo=False, **params):
        id = id or self.nombre_libre({"RETARDO": "LAG", "ADELANTO": "LDLG", "INTEGRADOR": "INT", "SUMADOR": "SUM",
                                      "GANANCIA": "GAN", "REFERENCIA": "REF", "CONSTANTE": "CTE", "SATURACION": "SAT", "FORTRAN": "F", "TIMER": "TMR", "A_ENTERO": "ENT", "A_REAL": "REA", "MENSAJE": "MSJ",
                                      "PUERTO_E": "ENT", "PUERTO_S": "SAL"}.get(tipo, tipo.lstrip("#")))
        if id in self.componentes:
            raise ValueError("Ya existe un componente «%s»" % id)
        if tipo.startswith("#") and tipo[1:] not in self.bloques:
            raise ValueError("No está la definición del bloque %s" % tipo[1:])
        p = self._nuevo(id, tipo).bloque.defectos()
        for k, v in params.items():
            if k not in p:
                raise ValueError("%s no tiene el parámetro %s" % (tipo, k))
            p[k] = str(v)
        if tipo in ("ENTRADA", "SALIDA") and "SENAL" not in params:         # que la señal de arranque sirva en esta clase
            hay = de_clase(tipo, self.clase)
            if hay and p["SENAL"] not in hay:
                p["SENAL"] = hay[0]
        c = self.componentes[id] = self._nuevo(id, tipo, int(x), int(y), rot % 4, bool(espejo), dict(p))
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
        sep = "_" if self.componentes[nuevo].definido else "."
        self.orden_var = [nuevo if v == viejo else nuevo + v[len(viejo):] if v.startswith(viejo + sep) else v
                          for v in self.orden_var]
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
                if viejo and p.clase in ("expresion", "puntos", "icon", "codigo", "mensaje"):
                    c.params[p.nombre] = renombrar(c.params[p.nombre], viejo, nuevo, p.clase == "mensaje")

    def ordenar_var(self):
        hay = [v for v, _, _ in self.variables()]
        self.orden_var = [v for v in self.orden_var if v in hay]
        self.orden_var += [v for v in hay if v not in self.orden_var]

    def plano(self):
        """Componentes con los bloques del usuario desarmados."""
        if not any(c.definido for c in self.componentes.values()):
            return self
        from .plano import aplanar
        return aplanar(self).doc

    def variables(self):
        """[(nombre, descripción, componente que la define)] sin ordenar."""
        r = []
        for c in self.plano().componentes.values():
            if c.tipo in ("SCOPE", "REFERENCIA"):
                r.append((c.id, c.params["DESCRIPCION"], c.id))
            elif c.tipo in ("TIMER", "MENSAJE"):
                r += [("%s.%s" % (c.id, m), "Memoria de %s" % c.id, c.id) for m in (
                    TIMERS.get(c.params["TIPO"], ()) if c.tipo == "TIMER" else ("ANT",))]
                r.append((c.id + ".ULTIMO", "Tiempo del último paso", c.id))
            elif c.tipo == "FORTRAN":
                r += [("%s.%s" % (c.id, m), "Memoria de %s" % c.id, c.id) for m in lista(c.params["MEMORIAS"])]
                if c.params["PASO"].strip():
                    r.append((c.id + ".ULTIMO", "Tiempo del último paso", c.id))
        return r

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
        return [(c.id, i, d) for c in self.plano().componentes.values() for i, d in enumerate(c.bloque.estados)]

    @property
    def modo(self):
        return "" if self.es_bloque else CLASES[self.clase].modo

    @property
    def ic(self):
        return CLASES[self.clase].ic

    @property
    def it(self):
        return CLASES[self.clase].it

    # ---- bloques del usuario -----------------------------------------------------------------------------------------
    def dependencias(self, nombres):
        """Definiciones que hacen falta para usar esos bloques, con los que tienen adentro."""
        r, faltan = OrderedDict(), list(nombres)
        while faltan:
            n = faltan.pop(0)
            if n in self.bloques and n not in r:
                r[n] = self.bloques[n]
                faltan += [c["tipo"][1:] for c in r[n]["componentes"] if c["tipo"].startswith("#")]
        return r

    def traer_bloques(self, defs):
        """Incorpora definiciones. Si ya hay otra distinta con ese nombre, entra con uno nuevo. Devuelve {nombre: nombre usado}."""
        usa = {}
        for n, d in defs.items():
            m, k = n, 2
            while m in self.bloques and self.bloques[m] != d:
                m, k = "%s_%d" % (n, k), k + 1
            usa[n] = m
        for n, d in defs.items():
            if usa[n] not in self.bloques:
                d = json.loads(json.dumps(d))
                d["nombre"] = usa[n]
                for c in d["componentes"]:
                    if c["tipo"][1:] in usa and c["tipo"].startswith("#"):
                        c["tipo"] = "#" + usa[c["tipo"][1:]]
                self.bloques[usa[n]] = d
        return usa

    def poner_bloque(self, nombre, d):
        """Cambia el interior de un bloque y acomoda los parámetros en todos los lugares donde se usa."""
        viejo, self.bloques[nombre] = self.bloques.get(nombre), d
        if viejo is None:
            return
        cambio = {}
        for clase in ("con", "icon"):
            a, b = [f["nombre"] for f in viejo[clase]], [f["nombre"] for f in d[clase]]
            dif = [(x, y) for x, y in zip(a, b) if x != y]
            if len(a) == len(b) and len(dif) == 1:          # se renombró un parámetro: conserva su valor
                cambio[dif[0][1]] = dif[0][0]
        defectos = self.bloques.bloque(nombre).defectos()

        def acomoda(q):
            return {n: q.get(cambio.get(n, n), v) for n, v in defectos.items()}
        for c in self.componentes.values():
            if c.tipo == "#" + nombre:
                c.params = acomoda(c.params)
        for n, x in list(self.bloques.items()):
            if any(c["tipo"] == "#" + nombre and acomoda(c["params"]) != c["params"] for c in x["componentes"]):
                x = json.loads(json.dumps(x))
                for c in x["componentes"]:
                    if c["tipo"] == "#" + nombre:
                        c["params"] = acomoda(c["params"])
                self.bloques[n] = x
        self.ordenar_var()

    def renombrar_bloque(self, viejo, nuevo):
        nuevo = nuevo.strip().upper()
        if nuevo == viejo:
            return viejo
        if not NOMBRE.match(nuevo) or len(nuevo) > 16:
            raise ValueError("Nombre no válido: letras, números y _, hasta 16, empezando con letra")
        if nuevo in self.bloques:
            raise ValueError("Ya existe un bloque «%s»" % nuevo)
        todos = json.loads(json.dumps(self.bloques))
        self.bloques.clear()
        for n, d in todos.items():
            for c in d["componentes"]:
                if c["tipo"] == "#" + viejo:
                    c["tipo"] = "#" + nuevo
            if n == viejo:
                n = d["nombre"] = nuevo
            self.bloques[n] = d
        for c in self.componentes.values():
            if c.tipo == "#" + viejo:
                c.tipo = "#" + nuevo
        return nuevo

    # ---- copiar y pegar ----------------------------------------------------------------------------------------------
    def copiar(self, ids):
        ids = set(ids)
        usados = {n for i in ids if i in self.componentes for p in self.componentes[i].bloque.parametros
                  for n in nombres_param(p, self.componentes[i].params[p.nombre])}
        tipos = [self.componentes[i].tipo[1:] for i in ids if i in self.componentes and self.componentes[i].definido]
        return {"bloques": self.dependencias(tipos), "grupos": {n: g for n, g in self.grupos.items() if set(g) <= ids},
                "con": [asdict(f) for f in self.con if f.nombre in usados],
                "icon": [asdict(f) for f in self.icon if f.nombre in usados],
                "componentes": [asdict(c) for i, c in self.componentes.items() if i in ids],
                "cables": [asdict(c) for i, c in self.cables.items() if i in ids]}

    def pegar(self, datos, dx=0, dy=0):
        """Pega con nombres nuevos si hacen falta y trae los CON e ICON que falten. Devuelve los ids creados."""
        creados, nuevo, hay = [], {}, {f.nombre for f in self.con + self.icon}
        usa = self.traer_bloques(datos.get("bloques", {}))
        self.con += [FilaCon(**f) for f in datos["con"] if f["nombre"] not in hay]
        self.icon += [FilaIcon(**f) for f in datos["icon"] if f["nombre"] not in hay]
        for d in datos["componentes"]:
            id = d["id"] if d["id"] not in self.componentes else self.nombre_libre(d["id"])
            tipo = "#" + usa[d["tipo"][1:]] if d["tipo"].startswith("#") else d["tipo"]
            self.agregar(tipo, d["x"] + dx, d["y"] + dy, id, d["rot"], d["espejo"], **d["params"])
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
        r = {"formato": FORMATO, "nombre": self.nombre, "clase": self.clase, "descripcion": self.descripcion,
                "psse": self.psse, "lugar": dict(self.lugar),
                "componentes": [asdict(c) for c in self.componentes.values()],
                "cables": [{"id": c.id, "puntos": [list(p) for p in c.puntos]} for c in self.cables.values()],
                "con": [asdict(f) for f in self.con], "icon": [asdict(f) for f in self.icon],
                "grupos": {n: list(g) for n, g in self.grupos.items()}, "orden_var": list(self.orden_var)}
        if not self.es_bloque:
            r["bloques"] = dict(self.bloques)
        return r

    @classmethod
    def de_dict(cls, d):
        if not isinstance(d, dict) or d.get("formato") != FORMATO:
            raise ValueError("El archivo no es un modelo de esta versión del editor")
        o = cls(d["nombre"], d["clase"])
        o.descripcion = d["descripcion"]
        o.lugar.update(d.get("lugar") or {"BARRA": d["barra"], "ID": d["maquina"]})          # los primeros archivos tenían sólo barra y máquina
        o.psse = d["psse"]
        o.orden_var = list(d["orden_var"])
        for n, b in d.get("bloques", {}).items():
            o.bloques[n] = b
        for c in d["componentes"]:
            p = {} if c["tipo"].startswith("#") else BLOQUES[c["tipo"]].defectos()
            p.update(c["params"])
            o.componentes[c["id"]] = o._nuevo(c["id"], c["tipo"], c["x"], c["y"], c["rot"], c["espejo"], dict(p))
        for c in d["cables"]:
            o.cables[c["id"]] = Cable(c["id"], [tuple(p) for p in c["puntos"]])
        o.con = [FilaCon(**f) for f in d["con"]]
        o.icon = [FilaIcon(**f) for f in d["icon"]]
        o.grupos = OrderedDict((n, list(g)) for n, g in d["grupos"].items())
        o._limpiar_grupos()
        if not o.es_bloque:                        # un interior recién usa sus definiciones cuando se lo comparte
            o.ordenar_var()
        return o

    def icon_propios(self):
        """Los ICON que agrega el generador con los datos del equipo que PSSE no le pasa al modelo: se pueden usar como los de la planilla."""
        if self.clase not in CLASES:              # el interior de un bloque
            return []
        q = EQUIPOS[CLASES[self.clase].equipo]
        return [FilaIcon("EQ_" + k, self.lugar[k] if CAMPOS[k].clase == "barra" else "'%s'" % self.lugar[k], CAMPOS[k].titulo) for k in q.guarda]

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
