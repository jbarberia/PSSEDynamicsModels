"""Definición de los bloques. Las coordenadas son enteras, en pasos de grilla y relativas al centro."""
from collections import OrderedDict, namedtuple

from .senales import ENTRADAS, SALIDAS

Puerto = namedtuple("Puerto", "nombre sentido x y")        # sentido: 'E' entrada, 'S' salida, 'N' neutro (etiqueta)
Parametro = namedtuple("Parametro", "nombre defecto descripcion clase opciones")


def _p(nombre, defecto, descripcion, clase="expresion", opciones=()):
    """clase: expresion (número, CON o cuenta) | puntos (tabla «x,y; x,y») | opcion | texto |
    nombres (lista separada por comas) | codigo (Fortran) | icon (nombre de un ICON) |
    nota (texto de varias líneas) | oculto (no se muestra en las propiedades)"""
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
        if self.tipo == "FORTRAN":
            return self.ancho, max(4, 2 * max(len(lista(params["ENTRADAS"])), len(lista(params["SALIDAS"]))))
        if self.tipo == "NOTA":
            return max(NOTA_MIN[0], int(params["ANCHO"])), max(NOTA_MIN[1], int(params["ALTO"]))
        if self.tipo == "MENSAJE":
            return self.ancho, max(4, 2 + 2 * len(lista(params["ENTRADAS"])))
        return self.ancho, self.alto

    def puertos(self, params):
        if self._puertos is not None:
            return [Puerto(*p) for p in self._puertos]
        a, _ = self.medidas(params)
        if self.tipo == "FORTRAN":
            return a_los_lados(lista(params["ENTRADAS"]), lista(params["SALIDAS"]), a)
        if self.tipo == "MENSAJE":
            return a_los_lados(["ACTIVA"] + lista(params["ENTRADAS"]), [], a)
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


def lista(texto):
    return [x.strip().upper() for x in str(texto).split(",") if x.strip()]


def a_los_lados(entradas, salidas, ancho):
    r = [Puerto(n, "E", -ancho // 2, 2 * i - (len(entradas) - 1)) for i, n in enumerate(entradas)]
    return r + [Puerto(n, "S", ancho // 2, 2 * i - (len(salidas) - 1)) for i, n in enumerate(salidas)]


def definido(nombre, d):
    """Bloque hecho por el usuario. `d` es su interior, como lo guarda Documento.a_dict()."""
    ps = {t: [c["id"] for c in sorted((c for c in d["componentes"] if c["tipo"] == t), key=lambda c: (c["y"], c["x"]))]
          for t in ("PUERTO_E", "PUERTO_S")}
    b = Bloque("#" + nombre, d["descripcion"] or nombre, "Mis bloques",
               [_p(f["nombre"], f["valor"], _con_unidad(f)) for f in d["con"]]
               + [_p(f["nombre"], f["valor"], f["descripcion"] or f["nombre"], "icon") for f in d["icon"]],
               ancho=12, alto=max(4, 2 * max(len(ps["PUERTO_E"]), len(ps["PUERTO_S"]))))
    b._puertos = a_los_lados(ps["PUERTO_E"], ps["PUERTO_S"], 12)
    return b


def _con_unidad(f):
    t = f["descripcion"] or f["nombre"]
    return "%s (%s)" % (t, f["unidad"]) if f["unidad"] else t


def _entero(v, defecto):
    try:
        return max(2, min(8, int(v)))
    except (TypeError, ValueError):
        return defecto


NOTA_MIN = (6, 4)
_DOS = [("E1", "E", -3, -1), ("E2", "E", -3, 1), ("S", "S", 3, 0)]

TIMERS = {"TON": ("ACT", "INI"), "TOF": ("ACT", "INI"), "TP": ("ACT", "INI", "ANT"), "TONR": ("ACT", "INI", "ACU"), "PULSO": ("ACT", "INI")}      # sus memorias
OPCIONALES = {("TIMER", "RESET")}          # entradas que pueden quedar sin conectar: valen cero
SIN_AVISO = {("TIMER", "Q"), ("TIMER", "ET")}      # salidas que no hace falta usar

_LISTA = [
    Bloque("ENTRADA", "Entrada de PSSE", "Señales",
           [_p("SENAL", "ETERM", "Señal que se lee", "opcion", ENTRADAS),
            _p("INICIO", "AUTO", "Al arrancar", "opcion", ("AUTO", "MIDE", "DESPEJA"))], puertos=[("S", "S", 4, 0)], alto=2),
    Bloque("SALIDA", "Salida a PSSE", "Señales",
           [_p("SENAL", "EFD", "Señal que se escribe", "opcion", SALIDAS),
            _p("INICIO", "AUTO", "Al arrancar", "opcion", ("AUTO", "PSSE", "DIAGRAMA"))], puertos=[("E1", "E", -4, 0)], alto=2),
    Bloque("BARRA", "Medición de barra", "Señales",
           [_p("MAGNITUD", "TENSION", "Magnitud", "opcion", ("TENSION", "FRECUENCIA", "ANGULO")),
            _p("NUMERO", "", "ICON con el número de barra", "icon")], puertos=[("S", "S", 4, 0)], alto=2),
    Bloque("RAMA", "Medición de rama", "Señales",
           [_p("MAGNITUD", "P", "Magnitud", "opcion", ("P", "Q", "S", "I", "R", "X")),
            _p("DESDE", "", "ICON con la barra donde se mide", "icon"), _p("HASTA", "", "ICON con la otra barra", "icon"),
            _p("CIRCUITO", "1", "Identificador del circuito, o un ICON", "texto")], puertos=[("S", "S", 4, 0)], alto=2),
    Bloque("CONSTANTE", "Constante", "Señales", [_p("VALOR", "1.0", "Valor"),
           _p("TIPO", "AUTO", "Sale como", "opcion", ("AUTO", "REAL", "ENTERO"))], puertos=[("S", "S", 3, 0)], ancho=6, alto=2),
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

    Bloque("TIMER", "Temporizador (como en un PLC)", "Digitales",
           [_p("TIPO", "TON", "Tipo", "opcion", tuple(TIMERS)), _p("PT", "1.0", "Tiempo PT (s)")],
           puertos=[("SET", "E", -6, -1), ("RESET", "E", -6, 1), ("Q", "S", 6, -1), ("ET", "S", 6, 1)], ancho=12),

    Bloque("A_ENTERO", "Real a entero", "Digitales",
           [_p("MODO", "REDONDEA", "Cómo", "opcion", ("REDONDEA", "TRUNCA", "ABAJO", "ARRIBA"))], puertos=[("E1", "E", -3, 0), ("S", "S", 3, 0)], ancho=6, alto=2),
    Bloque("A_REAL", "Entero a real", "Digitales", puertos=[("E1", "E", -3, 0), ("S", "S", 3, 0)], ancho=6, alto=2),
    Bloque("MENSAJE", "Mensaje al registro de PSSE", "Digitales",
           [_p("ENTRADAS", "V", "Valores que entran, separados por comas", "nombres"),
            _p("FORMATO", "Actúa con V = {V:.3}", "Mensaje", "mensaje"),
            _p("CUANDO", "SUBE", "Se manda", "opcion", ("SUBE", "CAMBIA", "MIENTRAS"))], ancho=12),

    Bloque("FORTRAN", "Fortran del usuario", "Propios",
           [_p("ENTRADAS", "U", "Entradas, separadas por comas", "nombres"), _p("SALIDAS", "Y", "Salidas", "nombres"),
            _p("MEMORIAS", "", "Memorias (cada una es una VAR)", "nombres"),
            _p("ENTEROS", "", "De esos nombres, los que son enteros", "nombres"),
            _p("DONDE", "AUTO", "«Una vez por paso» corre en", "opcion", ("AUTO", "MODE2", "MODE3", "TENTRY")),
            _p("CALCULO", "Y = U", "Cálculo", "codigo"), _p("INICIO", "", "Inicio", "codigo"),
            _p("PASO", "", "Una vez por paso", "codigo"), _p("INVERSA", "", "Inversa", "codigo"),
            _p("SUBPROGRAMAS", "", "Subrutinas y funciones", "codigo")], ancho=12),
    Bloque("PUERTO_E", "Entrada de un bloque", "Propios", [_p("DESCRIPCION", "", "Descripción", "texto")],
           puertos=[("S", "S", 4, 0)], alto=2),
    Bloque("PUERTO_S", "Salida de un bloque", "Propios", [_p("DESCRIPCION", "", "Descripción", "texto")],
           puertos=[("E1", "E", -4, 0)], alto=2),

    # x, y es su esquina de arriba a la izquierda: al agrandarla no se corre
    Bloque("NOTA", "Nota", "Notas",
           [_p("TEXTO", "Nota", "Texto", "nota"), _p("COLOR", "AMARILLO", "Color", "opcion", ("AMARILLO", "VERDE", "CELESTE", "ROSA", "GRIS")),
            _p("ANCHO", "16", "Ancho", "oculto"), _p("ALTO", "8", "Alto", "oculto")], puertos=[], ancho=16, alto=8),
]
BLOQUES = OrderedDict((b.tipo, b) for b in _LISTA)
FAMILIAS = list(OrderedDict.fromkeys(b.familia for b in _LISTA))
