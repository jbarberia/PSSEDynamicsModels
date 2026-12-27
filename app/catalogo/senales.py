"""Señales de PSSE que un modelo puede leer o escribir y clases de modelo, con las del curso PSSC-720 y su número (IC).

Las plantillas son las de equipos.py. Un equipo terminado en P es el mismo visto por una protección u otro tipo de modelo."""
from collections import OrderedDict, namedtuple

from .equipos import EQUIPOS

Senal = namedtuple("Senal", "descripcion lee referencia equipos")
Salida = namedtuple("Salida", "descripcion conocida lee pone equipos")
Clase = namedtuple("Clase", "descripcion ic salidas it equipo modo grupo despeja")

MAQ = ("MAQ", "XMAQ", "EOL", "MAQP")
_GRADOS = "57.29578 * ATAN2(AIMAG(%s), REAL(%s))"
ENTRADAS, SALIDAS, CLASES = OrderedDict(), OrderedDict(), OrderedDict()


def _e(equipos, *filas):
    for n, des, lee in filas:
        ENTRADAS[n] = Senal(des, lee, False, tuple(equipos.split()) if isinstance(equipos, str) else equipos)


_e(MAQ,
   ("ETERM", "Tensión en bornes (pu)", "{ETERM}"),
   ("ECOMP", "Tensión compensada (pu)", "{ECOMP}"),
   ("SPEED", "Desvío de velocidad (pu)", "{SPEED}"),
   ("PELEC", "Potencia activa (pu, base del sistema)", "{PELEC}"),
   ("QELEC", "Potencia reactiva (pu, base del sistema)", "{QELEC}"),
   ("PELEC_MB", "Potencia activa (pu, base de la máquina)", "{PELEC} * {SBASE} / {MBASE}"),
   ("QELEC_MB", "Potencia reactiva (pu, base de la máquina)", "{QELEC} * {SBASE} / {MBASE}"),
   ("PMECH", "Potencia mecánica (pu, base de la máquina)", "{PMECH}"),
   ("EFD", "Tensión de campo (pu)", "{EFD}"),
   ("XADIFD", "Corriente de campo (pu)", "{XADIFD}"),
   ("ANGLE", "Ángulo del rotor (grados)", "{ANGLE}"))
_e(tuple(n for n, e in EQUIPOS.items() if e.tiene_barra),
   ("BSFREQ", "Desvío de frecuencia en la barra (pu)", "{BSFREQ:IB}"))
_e(MAQ,
   ("VOTHSG", "Señal del estabilizador (pu)", "{VOTHSG}"),
   ("VUEL", "Señal del limitador de subexcitación (pu)", "{VUEL}"),
   ("VOEL", "Señal del limitador de sobreexcitación (pu)", "{VOEL}"),
   ("VREF", "Referencia de tensión: se despeja al inicializar", "{VREF}"),
   ("GREF", "Referencia del gobernador: se despeja al inicializar", "{GREF}"),
   ("LCREF", "Señal del control de carga de turbina (pu)", "{LCREF}"),
   ("IT_R", "Corriente real en bornes (pu, base de la máquina)", "REAL({ISORCE} * {SBASE} / {MBASE} - {VOLT:IB} / {ZSORCE})"),
   ("IT_I", "Corriente imaginaria en bornes (pu, base de la máquina)", "AIMAG({ISORCE} * {SBASE} / {MBASE} - {VOLT:IB} / {ZSORCE})"))
_e(("XMAQ",),
   ("SPEED_LP", "Desvío de velocidad de la unidad de baja presión (pu)", "{SPEED:MB}"),
   ("PELEC_LP", "Potencia activa de la unidad de baja presión (pu, base del sistema)", "{PELEC:MB}"))
_e(tuple(n for n, e in EQUIPOS.items() if e.tiene_barra),
   ("VBARRA", "Tensión de la barra (pu)", "ABS({VOLT:IB})"),
   ("ABARRA", "Ángulo de la barra (grados)", _GRADOS % (("{VOLT:IB}",) * 2)))
EOLICAS = (("WVLCTY", "Velocidad del viento (m/s)"), ("WTRBSP", "Desvío de velocidad de la turbina (pu)"), ("WPITCH", "Ángulo de paso (grados)"),
           ("WAEROT", "Cupla aerodinámica (pu, base de la máquina)"), ("WPCMND", "Orden de potencia activa (pu, base de la máquina)"),
           ("WQCMND", "Orden de potencia reactiva (pu, base de la máquina)"), ("WAUXSG", "Señal del control auxiliar"),
           ("WIPCMD", "Orden de corriente activa (pu, base de la máquina)"),
           ("WIQCMD", "Orden de corriente reactiva, positiva cuando inyecta (pu, base de la máquina)"), ("WEQCMD", "Orden de tensión reactiva (pu)"),
           ("WROTVD", "Tensión de rotor, eje d (pu)"), ("WROTVQ", "Tensión de rotor, eje q (pu)"), ("WROTID", "Corriente de rotor, eje d (pu)"),
           ("WROTIQ", "Corriente de rotor, eje q (pu)"), ("WNDSP1", "Señal libre 1 entre modelos eólicos"),
           ("WNDSP2", "Señal libre 2 entre modelos eólicos"), ("WNDSP3", "Señal libre 3 entre modelos eólicos"))
_e(("EOL",), *((n, d, "{%s:IX}" % n) for n, d in EOLICAS))
_e("CARGA",
   ("PESTATICA", "Potencia activa de la carga estática a la tensión actual (pu, base del sistema)", "REAL(ESTATICA())"),
   ("QESTATICA", "Potencia reactiva de la carga estática a la tensión actual (pu, base del sistema)", "AIMAG(ESTATICA())"))
_e("LINEA RAMA TRAFO2", *(("%s_RAMA" % n, d + " de la rama propia, desde la primera barra", "FLUJO(%d, {#BARRA}, {#BARRA2}, {#ID})" % k)
                          for k, (n, d) in enumerate((("P", "Potencia activa (MW)"), ("Q", "Potencia reactiva (Mvar)"),
                                                     ("S", "Potencia aparente (MVA)"), ("I", "Corriente (pu, base del sistema)"),
                                                     ("R", "Resistencia aparente (pu)"), ("X", "Reactancia aparente (pu)")), 1)))
_e("SHUNT SHUNTP",
   ("BSHUNT", "Susceptancia del shunt (pu, base del sistema)", "{BSWICH:IX}"),
   ("SWSREF", "Referencia de tensión del shunt (pu)", "{SWSREF:IX}"),
   ("SWSAUX", "Señal auxiliar del shunt (pu)", "{SWSAUX:IX}"))
_e("FACTS FACTSP",
   ("FCVSET", "Consigna de tensión del FACTS (pu)", "{FCVSET}"),
   ("FCTREF", "Referencia dinámica del FACTS", "{FCTREF}"),
   ("FCTSIG", "Señal auxiliar del FACTS", "{FCTSIG:1, IDX}"))
_e("IND INDP",
   ("IMELTRQ", "Cupla eléctrica (pu)", "{IMELTRQ}"), ("IMLDTRQ", "Cupla de carga (pu)", "{IMLDTRQ}"))
_CC = (("SETVAL", "Consigna de potencia o corriente (MW o A)", "{SETVAL}"), ("VDCR", "Tensión de cc del rectificador (V)", "{VDCR}"),
       ("VDCI", "Tensión de cc del inversor (V)", "{VDCI}"), ("IDC", "Corriente de cc (A)", "{DC}"),
       ("ALFA", "Ángulo de encendido (grados)", "{ALFA}"), ("GAMA", "Ángulo de extinción (grados)", "{GAMA}"))
_e("DC2 DC2P", *_CC)
_e("DC2 DC2P VSC VSCP", ("VBARRA2", "Tensión de la barra del segundo conversor (pu)", "ABS({VOLT:IB2})"))
for _t, _p, _q in ((1, "{PACR}", "{QACR}"), (2, "{PACI}", "{QACI}")):
    _e("DC2 DC2P", ("PAC%d" % _t, "Potencia activa que toma el conversor %d (pu, base del sistema)" % _t, _p),
       ("QAC%d" % _t, "Potencia reactiva que toma el conversor %d (pu, base del sistema)" % _t, _q))
_e("DC2 DC2P", ("DC2SIG", "Señal auxiliar 1 de la línea de cc", "{DC2SIG:1, IDC}"))
_e("VSC VSCP", ("VSCSIG", "Señal auxiliar 1 de la línea VSC", "{VSCSIG:1, IDC}"))
_e("MTDC MTDCP", ("DCMSIG", "Señal auxiliar 1 de la línea multiterminal", "{DCMSIG:1, IDC}"))

for _n in ("VREF", "GREF"):
    ENTRADAS[_n] = ENTRADAS[_n]._replace(referencia=True)


def _s(equipos, *filas):
    """(nombre, descripción, conocida, lectura del valor inicial, escritura). conocida: PSSE ya la tiene cuando el modelo arranca."""
    for n, des, conocida, lee, pone in filas:
        SALIDAS[n] = Salida(des, conocida, lee, pone, tuple(equipos.split()) if isinstance(equipos, str) else equipos)


def _directa(n, des, conocida, indice=""):
    x = "{%s%s}" % (n, indice)
    return n, des, conocida, x, x


_s(MAQ, _directa("EFD", "Tensión de campo (pu)", True), _directa("PMECH", "Potencia mecánica (pu, base de la máquina)", True),
   _directa("VOTHSG", "Señal del estabilizador (pu)", False), _directa("VUEL", "Señal del limitador de subexcitación (pu)", False),
   _directa("VOEL", "Señal del limitador de sobreexcitación (pu)", False), _directa("ECOMP", "Tensión compensada (pu)", False),
   _directa("LCREF", "Señal del control de carga de turbina (pu)", False),
   _directa("VREF", "Referencia de tensión (pu)", True), _directa("GREF", "Referencia del gobernador (pu)", True))
_s("XMAQ", ("PMECH_LP", "Potencia mecánica de la unidad de baja presión (pu, su base)", True, "{PMECH:MB}", "{PMECH:MB}"))
_s("EOL", *(_directa(n, d, n in ("WPCMND", "WQCMND", "WIPCMD", "WIQCMD", "WEQCMD", "WROTVD", "WROTVQ", "WROTID", "WROTIQ"), ":IX") for n, d in EOLICAS))
SALIDAS["WTRBSP"] = SALIDAS["WTRBSP"]._replace(conocida=True, lee="0.0")       # arranca en cero: en 36 lo que hay en PSSE puede ser cualquier cosa
_s("AUX", ("AUXILIAR", "Señal auxiliar para la línea de cc o el FACTS", False, "", "CALL AUXOUT(IDVX, IDVT, ISGX, %s)"))
_s("SHUNTP", _directa("SWSREF", "Referencia de tensión del shunt (pu)", True, ":IX"), _directa("SWSAUX", "Señal auxiliar del shunt (pu)", False, ":IX"))
_s("DC2P", _directa("SETVAL", "Consigna de potencia o corriente (MW o A)", True))
_s("INDP", _directa("IMLDTRQ", "Cupla de carga (pu)", True))
# inyecciones: el valor queda en una variable S_ y lo usa INYECTA (ver fortran/inyeccion.py)
_GEN = "{PELEC}", "{QELEC}", " / MAX({ETERM}, 0.01) * {SBASE} / {MBASE}"
_s("MAQ EOL",
   ("PGEN", "Potencia activa generada (pu, base del sistema)", True, _GEN[0], "S_"), ("QGEN", "Potencia reactiva generada (pu, base del sistema)", True, _GEN[1], "S_"),
   ("IPGEN", "Corriente activa generada (pu, base de la máquina)", True, _GEN[0] + _GEN[2], "S_"),
   ("IQGEN", "Corriente reactiva generada (pu, base de la máquina)", True, _GEN[1] + _GEN[2], "S_"))
_s("MAQ", ("EINT", "Tensión interna, detrás de ZSORCE (pu)", True, "ABS({ISORCE} * {SBASE} / {MBASE} * {ZSORCE})", "S_"),
   ("DELTA", "Ángulo de la tensión interna (grados)", True, _GRADOS % (("{ISORCE} * {SBASE} / {MBASE} * {ZSORCE}",) * 2), "S_"),
   ("VELOCIDAD", "Desvío de velocidad del rotor (pu)", True, "0.0", "{SPEED}"))
_s("CARGA", ("PCARGA", "Potencia activa que consume la carga (pu, base del sistema)", True, "REAL(ESTATICA())", "S_"),
   ("QCARGA", "Potencia reactiva que consume la carga (pu, base del sistema)", True, "AIMAG(ESTATICA())", "S_"))
_s("SHUNT", ("BSVC", "Susceptancia total, capacitiva positiva (pu, base del sistema)", True, "{BSWICH:IX}", "S_"),
   ("IQSVC", "Corriente total, capacitiva positiva (pu, base del sistema)", True, "{BSWICH:IX} * ABS({VOLT:IB})", "S_"))
_s("FACTS", ("QFACTS", "Potencia reactiva entregada a la barra (pu, base del sistema)", True, "-{FQSHNT}", "S_"),
   ("IQFACTS", "Corriente capacitiva entregada a la barra (pu, base del sistema)", True, "-{FQSHNT} / MAX(ABS({VOLT:IB}), 0.01)", "S_"))
_s("IND", ("PMOTOR", "Potencia activa que toma la máquina (pu, base del sistema)", True, "{VAR:L+4}", "S_"),
   ("QMOTOR", "Potencia reactiva que toma la máquina (pu, base del sistema)", True, "{VAR:L+5}", "S_"))
_TERMINALES = {"DC2": ("{PACR}", "{QACR}", "{PACI}", "{QACI}"), "VSC": tuple("%s{VSC%s:%d, IDC}" % (s, x, n) for n in (1, 2) for s, x in (("-", "PAC"), ("-", "QAC"))),
               "MTDC": tuple("{%s:%d, IDC}" % (x, n) for n in (1, 2, 3, 4) for x in ("PAC", "QAC"))}
INICIAL_CC = {(q, "%s%d" % ("PQ"[i % 2], i // 2 + 1)): x for q, xs in _TERMINALES.items() for i, x in enumerate(xs)}
_s("DC2 VSC MTDC", *(("%s%d" % (x, n), "Potencia %s que toma de la red el conversor %d (pu, base del sistema)" % (t, n), True, "", "S_")
                     for n in (1, 2, 3, 4) for x, t in (("P", "activa"), ("Q", "reactiva"))))

# juegos de salidas admitidos en cada modelo que inyecta; en cada lugar va una de las alternativas
_PQ = (("PGEN", "IPGEN"), ("QGEN", "IQGEN"))
JUEGOS = {"MAQ": (_PQ, (("EINT",), ("DELTA",))), "EOL": (_PQ,), "CARGA": ((("PCARGA",), ("QCARGA",)), (("PCARGA",),), (("QCARGA",),)),
          "SHUNT": ((("BSVC", "IQSVC"),),), "FACTS": ((("QFACTS", "IQFACTS"),),), "IND": ((("PMOTOR",), ("QMOTOR",)),)}
for _q, _ns in (("DC2", (2,)), ("VSC", (2,)), ("MTDC", (2, 3, 4))):
    JUEGOS[_q] = tuple(tuple(("%s%d" % (x, n),) for n in range(1, k + 1) for x in "PQ") for k in _ns)


def _c(grupo, modo, *filas):
    """modo: control (escribe una señal), inyecta (corriente en cada iteración de la red), rele (T-ENTRY, con la red resuelta) o
    principal (relé que PSSE sólo llama por el programa principal)."""
    for clave, des, ic, equipo, salidas, *resto in filas:
        it = resto[0] if resto else {"control": 0, "inyecta": 1, "rele": 2, "principal": 1}[modo]
        CLASES[clave] = Clase(des, ic, tuple(salidas.split()), it, equipo, modo, grupo, tuple(resto[1].split()) if len(resto) > 1 else ("VREF", "GREF"))


_c("Generación", "control",
   ("EXC", "Sistema de excitación", 4, "MAQ", "EFD"), ("GOV", "Turbina y gobernador", 5, "MAQ", "PMECH"),
   ("XGOV", "Gobernador de máquina compuesta", 11, "XMAQ", "PMECH PMECH_LP"), ("STAB", "Estabilizador", 3, "MAQ", "VOTHSG"),
   ("UEL", "Limitador de subexcitación", 9, "MAQ", "VUEL"), ("OEL", "Limitador de sobreexcitación", 10, "MAQ", "VOEL"),
   ("COMP", "Compensador de tensión", 2, "MAQ", "ECOMP"), ("LCFB", "Control de carga de turbina", 23, "MAQ", "LCREF"))
_c("Generación", "inyecta", ("GEN", "Generador", 1, "MAQ", "PGEN QGEN IPGEN IQGEN EINT DELTA VELOCIDAD"))
_c("Eólica y solar", "inyecta", ("WGEN", "Generador o convertidor", 101, "EOL", "PGEN QGEN IPGEN IQGEN", 1, "WIPCMD WIQCMD WPCMND WQCMND WEQCMD"))
_c("Eólica y solar", "control",
   ("WELE", "Control eléctrico", 102, "EOL", "WIPCMD WIQCMD WEQCMD WPCMND WQCMND WROTVD WROTVQ WROTID WROTIQ"),
   ("WMEC", "Turbina (mecánico)", 103, "EOL", "WTRBSP"), ("WPIT", "Control de paso", 104, "EOL", "WPITCH"),
   ("WAER", "Aerodinámico", 105, "EOL", "WAEROT"), ("WRAF", "Ráfaga de viento", 106, "EOL", "WVLCTY"),
   ("WAUX", "Control auxiliar", 107, "EOL", "WAUXSG WPCMND WQCMND"))
_c("Carga y motores", "inyecta", ("CARGA", "Característica de carga", 12, "CARGA", "PCARGA QCARGA"),
   ("IND", "Máquina de inducción", 25, "IND", "PMOTOR QMOTOR"))
_c("Compensación y corriente continua", "inyecta",
   ("SHUNT", "Shunt controlado (SVC)", 24, "SHUNT", "BSVC IQSVC"), ("FACTS", "FACTS en derivación (STATCOM)", 21, "FACTS", "QFACTS IQFACTS"),
   ("DC2", "Línea de cc de dos terminales", 18, "DC2", "P1 Q1 P2 Q2"),
   ("MTDC", "Línea de cc multiterminal", 19, "MTDC", "P1 Q1 P2 Q2 P3 Q3 P4 Q4"), ("VSC", "Línea de cc VSC", 20, "VSC", "P1 Q1 P2 Q2"))
_c("Compensación y corriente continua", "control", ("AUX", "Señal auxiliar de cc o FACTS", 17, "AUX", "AUXILIAR"))
_c("Protecciones", "principal", ("RLIN", "Relé de línea", 14, "LINEA", "", 0), ("RCAR", "Relé de carga", 13, "CARGA", ""))
_c("Protecciones", "rele", *((k, "Protección de " + d, ic, q, "") for k, d, ic, q in (
    ("PTR3", "transformador de tres arrollamientos", 403, "TRAFO3"), ("PBAR", "barra", 404, "BUS"), ("PMAQ", "máquina", 405, "MAQP"),
    ("PDC2", "cc de dos terminales", 406, "DC2P"), ("PMTD", "cc multiterminal", 407, "MTDCP"), ("PVSC", "cc VSC", 408, "VSCP"),
    ("PFAC", "FACTS", 409, "FACTSP"), ("PSHU", "shunt controlado", 410, "SHUNTP"), ("PIND", "máquina de inducción", 513, "INDP"))))
_c("Dispositivos de rama", "rele", ("DRAM", "Dispositivo de rama", 301, "RAMA", ""), ("DTR2", "Dispositivo de transformador de dos arrollamientos", 302, "TRAFO2", ""),
   ("DTR3", "Dispositivo de transformador de tres arrollamientos", 303, "TRAFO3", ""))
_c("Otros", "rele", ("REL", "Otro de máquina (relés y maniobras)", 505, "MAQP", "VREF GREF"), ("ORAM", "Otro de rama", 501, "RAMA", ""),
   ("OTR2", "Otro de transformador de dos arrollamientos", 502, "TRAFO2", ""), ("OTR3", "Otro de transformador de tres arrollamientos", 503, "TRAFO3", ""),
   ("OBAR", "Otro de barra", 504, "BUS", ""), ("ODC2", "Otro de cc de dos terminales", 506, "DC2P", "SETVAL"), ("OMTD", "Otro de cc multiterminal", 507, "MTDCP", ""),
   ("OVSC", "Otro de cc VSC", 508, "VSCP", ""), ("OFAC", "Otro de FACTS", 509, "FACTSP", ""), ("OSHU", "Otro de shunt controlado", 510, "SHUNTP", "SWSREF SWSAUX"),
   ("OCAR", "Otro de carga", 511, "CARGAP", ""), ("MISC", "Misceláneo, sin equipo", 512, "MISC", ""), ("OIND", "Otro de máquina de inducción", 513, "INDP", "IMLDTRQ"))

def de_clase(tipo, clase):
    """Señales que se pueden usar en un bloque ENTRADA o SALIDA de un modelo de esa clase."""
    if clase not in CLASES:
        return []
    c = CLASES[clase]
    return [n for n, s in ENTRADAS.items() if c.equipo in s.equipos] if tipo == "ENTRADA" else [n for n in SALIDAS if n in c.salidas]


# lo que hay que saber de una clase para que PSSE la use bien (medido en 34 y 36)
_EOLICA = ("Las señales entre modelos eólicos sólo valen si hay un modelo que las escribe: PSSE 36 no las pone en cero y quedan con cualquier valor.")
NOTAS = {
    **{k: _EOLICA for k in ("WMEC", "WPIT", "WAER", "WAUX")},
    "WGEN": "Usalo con controles eléctricos propios (clase 102). Con REECA1 de PSSE no sirve: la red deja de tomar la corriente de este modelo. "
            "Un control propio con REGCA1 de PSSE sí funciona.",
    "PIND": "El registro sale con el tipo 513, no 413: PSSE 34 y 36 leen un modelo 413 pero nunca lo llaman (en su lugar repiten el modelo de "
            "protección anterior).",
}
