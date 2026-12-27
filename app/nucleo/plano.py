"""Desarma los bloques del usuario: cada uno se reemplaza por su interior, con los parámetros puestos y nombres «BLOQUE_COMPONENTE».
Lo de adentro se ubica lejos y se une con los puertos por etiquetas, así el resto del programa ve un diagrama común."""
from collections import namedtuple

from .documento import Cable, Documento
from .expresiones import nombres_param, sustituir, texto_de
from .redes import Mensaje

Plano = namedtuple("Plano", "doc origen mensajes")      # origen[id del plano] -> componente que se ve en el modelo
LEJOS = 100000


def aplanar(doc):
    p = Plano(Documento(doc.nombre, doc.clase), {}, [])
    d = p.doc
    d.descripcion, d.lugar, d.psse = doc.descripcion, dict(doc.lugar), doc.psse
    d.con, d.icon, d.orden_var = doc.con, doc.icon, doc.orden_var
    _volcar(p, doc, "", None, None, (), [0])
    return p


def _etiqueta(p, x, y, nombre, top):
    id = "@%d" % len(p.doc.componentes)
    p.doc.componentes[id] = p.doc._nuevo(id, "ETIQUETA", x, y, 0, False, {"NOMBRE": nombre})
    p.origen[id] = top


def _volcar(p, src, prefijo, mapa, top, abiertos, cuenta):
    """mapa: parámetro del bloque -> expresión del modelo (None en el modelo mismo)."""
    dx, cuenta[0] = LEJOS * cuenta[0], cuenta[0] + 1
    inst = prefijo[:-1]
    for c in src.componentes.values():
        id = prefijo + c.id
        while id in p.doc.componentes:
            id += "_"
        yo = top or c.id
        if c.tipo in ("PUERTO_E", "PUERTO_S"):
            if mapa is None:
                p.mensajes.append(Mensaje("error", "%s: las entradas y salidas de bloque van sólo adentro de un bloque" % c.id, yo))
                continue
            u, = c.puertos()
            _etiqueta(p, u.x + dx, u.y, "@%s@%s" % (inst, c.id), yo)
            continue
        q = {}
        for x in c.bloque.parametros:
            v = c.params.get(x.nombre, x.defecto)
            if mapa is not None:
                if x.clase in ("expresion", "puntos", "icon"):
                    usa = {v.strip().upper()} - {""} if x.clase == "icon" else nombres_param(x, v)
                    for n in sorted(usa - set(mapa)):
                        p.mensajes.append(Mensaje("error", "%s: «%s» no es un parámetro del bloque %s" % (id, n, src.nombre), yo))
                    v = mapa.get(v.strip().upper(), v) if x.clase == "icon" else v if texto_de(v) is not None else sustituir(v, mapa)
                elif x.nombre == "DESCRIPCION":
                    v = "%s: %s" % (inst, v or c.id)
                elif c.tipo == "ETIQUETA":
                    v = "@%s@/%s" % (inst, v)
            q[x.nombre] = v
        if c.definido:
            n = c.tipo[1:]
            if n in abiertos or n not in src.bloques:
                p.mensajes.append(Mensaje("error", "%s: %s" % (id, "el bloque %s se contiene a sí mismo" % n if n in abiertos
                                                               else "falta la definición del bloque %s" % n), yo))
                continue
            for u in c.puertos():
                _etiqueta(p, u.x + dx, u.y, "@%s@%s" % (id, u.nombre), yo)
            _volcar(p, src.bloques.interior(n), id + "_", q, yo, abiertos + (n,), cuenta)
            continue
        k = p.doc.componentes[id] = p.doc._nuevo(id, c.tipo, c.x + dx, c.y, c.rot, c.espejo, q)
        k.mapa = mapa
        p.origen[id] = yo
    for c in src.cables.values():
        id = prefijo + c.id if mapa is None else "%s/%s" % (inst, c.id)
        p.doc.cables[id] = Cable(id, [(x + dx, y) for x, y in c.puntos])
        p.origen[id] = top or c.id
