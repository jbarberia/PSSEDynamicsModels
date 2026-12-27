"""Orden de cálculo de los bloques. Un lazo se corta en un bloque cuya salida sale de su estado."""


class LazoAlgebraico(Exception):
    def __init__(self, camino):
        super().__init__(" → ".join(camino))
        self.camino = camino


def ordenar(ids, previos, puede_cortar):
    """previos[id]: bloques que le dan señal. Devuelve [(acción, id)] con acción 'bloque', 'salida' (sólo la salida, desde el
    estado) o 'estado' (el cálculo pendiente de un bloque cortado)."""
    pasos, listos, cortados = [], set(), set()
    faltan = list(ids)
    while faltan:
        avance = False
        for i in list(faltan):
            if all(p in listos for p in previos[i]):
                pasos.append(("estado" if i in cortados else "bloque", i))
                listos.add(i)
                faltan.remove(i)
                avance = True
        if avance:
            continue
        quedan = [i for i in faltan if i not in cortados]
        corte = next((i for i in quedan if puede_cortar(i) and _camino(i, previos, listos)), None)
        if corte is None:
            raise LazoAlgebraico(next(c for c in (_camino(i, previos, listos) for i in quedan) if c))
        pasos.append(("salida", corte))
        cortados.add(corte)
        listos.add(corte)
    return pasos


def _camino(inicio, previos, listos):
    """Lazo que pasa por `inicio`, en el sentido de la señal, o None."""
    pila, visto = [(inicio, [inicio])], set()
    while pila:
        i, c = pila.pop()
        for p in previos[i]:
            if p == inicio:
                return [inicio] + c[::-1]
            if p not in listos and p not in visto:
                visto.add(p)
                pila.append((p, c + [p]))
    return None


def lazo(id, previos):
    """True si la señal que sale de `id` vuelve a entrarle."""
    return _camino(id, previos, set()) is not None
