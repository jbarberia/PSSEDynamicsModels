"""Definición de los bloques. Las coordenadas son enteras, en pasos de grilla y relativas al centro."""
from collections import OrderedDict, namedtuple

from .senales import ENTRADAS, SALIDAS

Puerto = namedtuple("Puerto", "nombre sentido x y")        # sentido: 'E' entrada, 'S' salida, 'N' neutro (etiqueta)
Parametro = namedtuple("Parametro", "nombre defecto descripcion clase opciones")


def _p(nombre, defecto, descripcion, clase="expresion", opciones=()):
    """clase: expresion (número, CON o cuenta) | puntos (tabla «x,y; x,y») | opcion | texto | icon (nombre de un ICON)"""
    return Parametro(nombre, defecto, descripcion, clase, tuple(opciones))


class Bloque:
    def __init__(self, tipo, titulo, familia, parametros=(), estados=(), corta=False, ancho=8, alto=4, puertos=None,
                 funcion=None, limitable=False):
        self.tipo, self.titulo, self.familia = tipo, titulo, familia
        self.parametros = list(parametros)
        if limitable:
            self.parametros += [_p("LIMITES", "NO", "Límites sin windup en la salida", "opcion", ("NO", "SI")),
                                _p("VMAX", "1.0", "Límite superior"), _p("VMIN", "-1.0", "Límite inferior")]
        self.estados = tuple(estados)      # descripción de cada STATE
        self.corta = corta                 # la salida depende sólo del estado: puede cortar un lazo
        self.ancho, self.alto = ancho, alto
        self.funcion = funcion             # raíz del nombre en ELEMBLOCKS
        self.limitable = limitable
        self._puertos = puertos

    def defectos(self):
        return OrderedDict((p.nombre, p.defecto) for p in self.parametros)

    def medidas(self, params):
        if self.tipo == "SUMADOR" and len(params.get("SIGNOS", "")) > 3:
            return 4, 2 * len(params["SIGNOS"])
        if self.tipo in ("MAXIMO", "MINIMO"):
            return self.ancho, max(4, 2 * _entero(params.get("ENTRADAS"), 2))
        return self.ancho, self.alto

    def puertos(self, params):
        if self._puertos is not None:
            return [Puerto(*p) for p in self._puertos]
        a, _ = self.medidas(params)
        s = Puerto("S", "S", a // 2, 0)
        if self.tipo == "SUMADOR":
            n = len(params.get("SIGNOS", ""))
            if n <= 3:
                lugar = [(-2, 0), (0, 2), (0, -2)]
                return [Puerto("E%d" % (i + 1), "E", *lugar[i]) for i in range(n)] + [s]
            return [Puerto("E%d" % (i + 1), "E", -a // 2, 2 * i - (n - 1)) for i in range(n)] + [s]
        if self.tipo in ("MAXIMO", "MINIMO"):
            n = _entero(params.get("ENTRADAS"), 2)
            return [Puerto("E%d" % (i + 1), "E", -a // 2, 2 * i - (n - 1)) for i in range(n)] + [s]
        return [Puerto("E1", "E", -a // 2, 0), s]


def _entero(v, defecto):
    try:
        return max(2, min(8, int(v)))
    except (TypeError, ValueError):
        return defecto


_DOS = [("E1", "E", -3, -1), ("E2", "E", -3, 1), ("S", "S", 3, 0)]

_LISTA = [
    Bloque("ENTRADA", "Entrada de PSSE", "Señales",
           [_p("SENAL", "ETERM", "Señal que se lee", "opcion", ENTRADAS)], puertos=[("S", "S", 4, 0)], alto=2),
    Bloque("SALIDA", "Salida a PSSE", "Señales",
           [_p("SENAL", "EFD", "Señal que se escribe", "opcion", SALIDAS)], puertos=[("E1", "E", -4, 0)], alto=2),
    Bloque("CONSTANTE", "Constante", "Señales", [_p("VALOR", "1.0", "Valor")], puertos=[("S", "S", 3, 0)], ancho=6, alto=2),
    Bloque("REFERENCIA", "Referencia propia (en VAR)", "Señales",
           [_p("DESCRIPCION", "Referencia", "Descripción de la VAR", "texto")], puertos=[("S", "S", 4, 0)], alto=2),
    Bloque("ETIQUETA", "Etiqueta de señal", "Señales",
           [_p("NOMBRE", "SENAL", "Las etiquetas con igual nombre quedan conectadas", "texto")],
           puertos=[("N", "N", 0, 0)], ancho=6, alto=2),
    Bloque("SCOPE", "Scope (registra una VAR)", "Señales",
           [_p("DESCRIPCION", "", "Descripción de la VAR", "texto")], puertos=[("E1", "E", 0, 0)], ancho=4, alto=3),

    Bloque("GANANCIA", "Ganancia", "Aritmética", [_p("K", "1.0", "Ganancia")], ancho=6),
    Bloque("SUMADOR", "Sumador", "Aritmética",
           [_p("SIGNOS", "+-", "Un signo por entrada: izquierda, abajo, arriba", "texto")], ancho=4, alto=4),
    Bloque("PRODUCTO", "Producto", "Aritmética", puertos=_DOS, ancho=6),
    Bloque("COCIENTE", "Cociente (E1/E2)", "Aritmética", puertos=_DOS, ancho=6),

    Bloque("INTEGRADOR", "Integrador", "Dinámicos", [_p("T", "1.0", "Constante de tiempo (s)")],
           ["Integrador"], corta=True, funcion="INT", limitable=True),
    Bloque("RETARDO", "Primer orden", "Dinámicos", [_p("K", "1.0", "Ganancia"), _p("T", "0.1", "Constante de tiempo (s)")],
           ["Primer orden"], corta=True, funcion="LAG", limitable=True),
    Bloque("ADELANTO", "Adelanto-retardo", "Dinámicos",
           [_p("K", "1.0", "Ganancia"), _p("T1", "1.0", "Tiempo de adelanto (s)"), _p("T2", "0.1", "Tiempo de retardo (s)")],
           ["Adelanto-retardo"], funcion="LDLG", limitable=True),
    Bloque("WASHOUT", "Washout", "Dinámicos", [_p("K", "1.0", "Ganancia"), _p("T", "10.0", "Constante de tiempo (s)")],
           ["Washout"], funcion="WSHOUT"),
    Bloque("PI", "PI", "Dinámicos", [_p("KP", "1.0", "Ganancia proporcional"), _p("KI", "1.0", "Ganancia integral (1/s)")],
           ["Integrador del PI"], funcion="PI", limitable=True),
    Bloque("PID", "PID", "Dinámicos",
           [_p("KP", "1.0", "Ganancia proporcional"), _p("KI", "1.0", "Ganancia integral (1/s)"),
            _p("KD", "0.1", "Ganancia derivativa (s)"), _p("TD", "0.02", "Tiempo del derivador (s)")],
           ["Integrador del PID", "Derivador del PID"], funcion="PID", limitable=True, ancho=10),

    Bloque("LIMITADOR", "Limitador", "No lineales",
           [_p("VMAX", "1.0", "Límite superior"), _p("VMIN", "-1.0", "Límite inferior")], ancho=6),
    Bloque("MAXIMO", "Máximo", "No lineales", [_p("ENTRADAS", "2", "Cantidad de entradas (2 a 8)", "texto")], ancho=6),
    Bloque("MINIMO", "Mínimo", "No lineales", [_p("ENTRADAS", "2", "Cantidad de entradas (2 a 8)", "texto")], ancho=6),
    Bloque("BANDA", "Banda muerta", "No lineales",
           [_p("ALTO", "0.001", "Borde superior"), _p("BAJO", "-0.001", "Borde inferior")], ancho=6),
    Bloque("SATURACION", "Saturación", "No lineales",
           [_p("SALE", "E*SE", "Salida", "opcion", ("E*SE", "SE")),
            _p("FORMA", "CUADRATICA", "Curva SE(E)", "opcion", ("CUADRATICA", "EXPONENCIAL", "POTENCIA")),
            _p("E1", "3.0", "E1"), _p("SE1", "0.05", "SE(E1)"), _p("E2", "4.0", "E2, mayor que E1"),
            _p("SE2", "0.3", "SE(E2)")]),
    Bloque("TABLA", "Tabla por puntos", "No lineales",
           [_p("PUNTOS", "0.0,0.0; 1.0,1.0", "Puntos, con X creciente", "puntos"),
            _p("FUERA", "MANTIENE", "Fuera de la tabla", "opcion", ("MANTIENE", "EXTRAPOLA"))]),
    Bloque("SELECTOR", "Selector por ICON", "No lineales",
           [_p("ICON", "", "ICON que elige: 0 pasa E1, otro valor pasa E2", "icon")], puertos=_DOS, ancho=6),
]
BLOQUES = OrderedDict((b.tipo, b) for b in _LISTA)
FAMILIAS = list(OrderedDict.fromkeys(b.familia for b in _LISTA))
