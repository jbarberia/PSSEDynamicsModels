"""Conexiones por contacto, como en PSCAD: extremo sobre puerto, extremo sobre cable o puerto sobre cable.
Dos cables que sólo se cruzan no se conectan."""
from collections import OrderedDict, namedtuple

from ..catalogo.bloques import OPCIONALES, SIN_AVISO

Mensaje = namedtuple("Mensaje", "nivel texto id")      # nivel: 'error' | 'aviso'


def en_tramo(p, a, b):
    return (min(a[0], b[0]) <= p[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
            and (a[0] == b[0] or a[1] == b[1]))


def en_cable(p, cable):
    return any(en_tramo(p, a, b) for a, b in zip(cable.puntos, cable.puntos[1:]))


def firma(doc):
    return {(c.id, p.nombre, p.x, p.y) for c in doc.componentes.values() for p in c.puertos()}, set(doc.cables)


class Redes:
    """red_de[(id, puerto)] -> número de red;  emisor[red] -> (id, puerto) o None;  receptores[red] -> lista"""

    def __init__(self, doc):
        self.ids = firma(doc)
        self._tipo = {c.id: c.tipo for c in doc.componentes.values()}
        self._padre = {}
        puertos = [((c.id, p.nombre), p) for c in doc.componentes.values() for p in c.puertos()]
        nodos = {k: (p.x, p.y) for k, p in puertos}
        for i in doc.cables:
            self._padre[("cable", i)] = ("cable", i)
        for k in nodos:
            self._padre[k] = k
        por_punto = {}
        for k, xy in nodos.items():
            if xy in por_punto:
                self._une(k, por_punto[xy])
            por_punto.setdefault(xy, k)
        extremos = {i: (c.puntos[0], c.puntos[-1]) for i, c in doc.cables.items()}
        self.nodos = set()                                   # puntos donde se dibuja la unión
        toques = {}
        for i, c in doc.cables.items():
            for k, xy in nodos.items():
                if en_cable(xy, c):
                    self._une(k, ("cable", i))
                    if xy not in extremos[i]:
                        self.nodos.add(xy)
                    toques.setdefault(xy, set()).add(i)
            for j, par in extremos.items():
                if j == i:
                    continue
                for xy in par:
                    if en_cable(xy, c):
                        self._une(("cable", i), ("cable", j))
                        if xy not in extremos[i]:
                            self.nodos.add(xy)
                        toques.setdefault(xy, set()).update((i, j))
        self.nodos |= {xy for xy, s in toques.items() if len(s) > 2 or (len(s) > 1 and xy in por_punto)}
        etiquetas = {}
        for c in doc.componentes.values():
            if c.tipo == "ETIQUETA":
                n = c.params["NOMBRE"].strip().upper()
                if n:
                    self._une((c.id, "N"), etiquetas.setdefault(n, (c.id, "N")))

        numero = {}
        self.red_de, self.red_cable = {}, {}
        self.emisores, self.receptores = OrderedDict(), OrderedDict()
        for k, p in puertos:
            r = numero.setdefault(self._raiz(k), len(numero))
            self.red_de[k] = r
            self.emisores.setdefault(r, [])
            self.receptores.setdefault(r, [])
            if p.sentido == "S":
                self.emisores[r].append(k)
            elif p.sentido == "E":
                self.receptores[r].append(k)
        for i in doc.cables:
            self.red_cable[i] = numero.setdefault(self._raiz(("cable", i)), len(numero))
        self.emisor = {r: (e[0] if e else None) for r, e in self.emisores.items()}

        # puntas de cable en el aire
        self.sueltas = []
        for i, par in extremos.items():
            for xy in par:
                if xy not in por_punto and not any(en_cable(xy, c) for j, c in doc.cables.items() if j != i):
                    self.sueltas.append((i, xy))

    def _raiz(self, k):
        while self._padre[k] != k:
            self._padre[k] = self._padre[self._padre[k]]
            k = self._padre[k]
        return k

    def _une(self, a, b):
        self._padre[self._raiz(a)] = self._raiz(b)

    def mensajes(self):
        m = []
        for r, e in self.emisores.items():
            if len(e) > 1:
                m.append(Mensaje("error", "Salidas unidas entre sí: %s" % ", ".join(k[0] for k in e), e[0][0]))
            if not e:
                for id, p in self.receptores[r]:
                    if (self._tipo[id], p) in OPCIONALES and len(self.receptores[r]) == 1 and r not in self.red_cable.values():
                        continue
                    m.append(Mensaje("error", "%s: la entrada %s no recibe ninguna señal" % (id, p), id))
        for r, e in self.emisores.items():
            if not self.receptores[r]:
                m += [Mensaje("aviso", "%s: la salida%s no se usa" % (id, "" if p == "S" else " " + p), id) for id, p in e
                      if (self._tipo[id], p) not in SIN_AVISO]
        for i, xy in self.sueltas:
            m.append(Mensaje("aviso", "Cable con una punta sin conectar", i))
        return m
