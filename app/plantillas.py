"""Un modelo chico y completo para cada clase: punto de partida al crear uno nuevo y acompañante en el caso de prueba.

Son diagramas genéricos con datos típicos, no la representación de un equipo real."""
from .catalogo import CLASES, EQUIPOS
from .ensayo import caso
from .nucleo import Documento, FilaCon, FilaIcon

_ANCHO = {"ENTRADA": 8, "SALIDA": 8, "BARRA": 8, "RAMA": 8, "REFERENCIA": 8, "SUMADOR": 4, "GANANCIA": 6, "CONSTANTE": 6, "PRODUCTO": 6, "LIMITADOR": 6, "FORTRAN": 12}


def _puerto(d, i, n):
    return next((q.x, q.y) for q in d.componentes[i].puertos() if q.nombre == n)


def _fila(d, y, *items):
    """Bloques en serie a la altura y. Cada uno: (tipo, nombre, parámetros[, segunda entrada]). La segunda entrada va debajo."""
    x, ant = 0, None
    for k, (tipo, nombre, par, *otra) in enumerate(items):
        a = _ANCHO.get(tipo, 8)
        x += (a // 2 + 6) if k else 0
        if otra and ant:
            x += 6                         # lugar para el bloque de abajo
        dy = 1 if tipo in ("PRODUCTO", "COCIENTE") and otra else 0
        c = d.agregar(tipo, x, y + dy, nombre, **par)
        if ant:
            d.conectar(_puerto(d, ant, "S"), _puerto(d, c.id, c.bloque.puertos(c.params)[0].nombre))
        if otra:
            t2, n2, p2 = otra[0]
            b = d.agregar(t2, x - 10, y + 7, n2, **p2)
            q = _puerto(d, nombre, "E2")
            d.conectar(_puerto(d, b.id, "S"), (q[0] if tipo == "SUMADOR" else q[0] - 1, y + 7), *(() if tipo == "SUMADOR" else ((q[0] - 1, q[1]),)), q)
        ant, x = nombre, x + a // 2


_E = lambda s, n=None, **k: ("ENTRADA", n or s, dict(SENAL=s, **k))
_S = lambda s, **k: ("SALIDA", "S" + s, dict(SENAL=s, **k))
_R = lambda n, des: ("REFERENCIA", n, dict(DESCRIPCION=des))
_SUM = lambda n, signos, *otra: ("SUMADOR", n, dict(SIGNOS=signos), *otra)
_LAG = lambda n, t, k="1.0", **q: ("RETARDO", n, dict(K=k, T=t, **q))
_PI = lambda n, kp, ki, a, b: ("PI", n, dict(KP=kp, KI=ki, LIMITES="SI", VMAX=a, VMIN=b))

# clase -> (CON, ICON, filas)
_DATOS = {
    "EXC": ("TR=0.02 KA=100 TE=0.05 EMAX=5 EMIN=0", "", [(_E("VREF"), _SUM("ERROR", "+-+", _E("ECOMP")),
            _LAG("REG", "TE", "KA", LIMITES="SI", VMAX="EMAX", VMIN="EMIN"), _S("EFD"))]),
    "GOV": ("R=0.05 T1=0.5 PMAX=1 PMIN=0", "", [(_E("GREF"), _SUM("ERROR", "+-", ("ENTRADA", "SPEED", dict(SENAL="SPEED"))),
            _LAG("VALVULA", "T1", "1/R", LIMITES="SI", VMAX="PMAX", VMIN="PMIN"), _S("PMECH"))]),
    "XGOV": ("R=0.05 T1=0.5 T2=0.5", "", [(_E("GREF"), _SUM("ERROR", "+-", _E("SPEED")), _LAG("ALTA", "T1", "1/R"), _S("PMECH")),
                                          (_R("REF_LP", "Referencia de la unidad de baja presión"), _SUM("ERROR_LP", "+-", _E("SPEED_LP")), _LAG("BAJA", "T2", "1/R"), _S("PMECH_LP"))]),
    "STAB": ("KS=5 TW=3 T1=0.15 T2=0.05 VMAX=0.05 VMIN=-0.05", "", [(_E("SPEED"), ("WASHOUT", "WO", dict(K="KS", T="TW")),
             ("ADELANTO", "FASE", dict(K="1.0", T1="T1", T2="T2")), ("LIMITADOR", "LIM", dict(VMAX="VMAX", VMIN="VMIN")), _S("VOTHSG"))]),
    "UEL": ("QMIN=-0.4 K=1 T=0.1 VMAX=0.2", "", [(("CONSTANTE", "UMBRAL", dict(VALOR="QMIN")), _SUM("ERROR", "+-", _E("QELEC_MB")),
            _LAG("LAG", "T", "K", LIMITES="SI", VMAX="VMAX", VMIN="0.0"), _S("VUEL"))]),
    "OEL": ("EMAX=3 K=0.1 T=1 VMIN=-0.2", "", [(("CONSTANTE", "UMBRAL", dict(VALOR="EMAX")), _SUM("ERROR", "+-", _E("EFD")),
            _LAG("LAG", "T", "K", LIMITES="SI", VMAX="0.0", VMIN="VMIN"), _S("VOEL"))]),
    "COMP": ("XC=0.05", "", [(_E("ETERM"), _SUM("SUMA", "+-", ("PRODUCTO", "CAIDA", {})), _S("ECOMP"))]),
    "LCFB": ("TP=1 KP=0 KI=0.01 LMAX=0.05", "", [(_R("PREF", "Potencia pedida"), _SUM("ERROR", "+-", _E("PELEC_MB")),
             _PI("PI1", "KP", "KI", "LMAX", "-LMAX"), _S("LCREF"))]),
    "GEN": ("H=4 D=1 F0=50", "", [
        (_E("PMECH", INICIO="DESPEJA"), _SUM("BALANCE", "+--", _E("PELEC_MB")), ("INTEGRADOR", "ROTOR", dict(T="2*H")), _S("VELOCIDAD", INICIO="DIAGRAMA"))]),
    "WGEN": ("TG=0.02", "", [(_E("WIPCMD"), _LAG("ACTIVA", "TG"), _S("IPGEN")),
                             (_E("WIQCMD"), _LAG("REACTIVA", "TG"), _S("IQGEN"))]),
    "WELE": ("KPP=0.2 KIP=2 KPV=1 KIV=5 IPMAX=1.1 IQMAX=0.5", "", [
        (_R("PREF", "Potencia pedida"), _SUM("ERROR_P", "+-", _E("PELEC_MB")), _PI("PI_P", "KPP", "KIP", "IPMAX", "0.0"), _S("WIPCMD")),
        (_R("VREF_E", "Tensión pedida"), _SUM("ERROR_V", "+-", _E("ETERM")), _PI("PI_V", "KPV", "KIV", "IQMAX", "-IQMAX"), _S("WIQCMD"))]),
    "WMEC": ("H=4", "", [(_R("PTURBINA", "Potencia de la turbina"), _SUM("BALANCE", "+-", _E("PELEC_MB")),
                          ("INTEGRADOR", "ROTOR", dict(T="2*H")), _S("WTRBSP"))]),
    "WPIT": ("KP=150 KI=25 TP=0.3 PMAX=27", "", [(_E("WTRBSP"), _PI("PI1", "KP", "KI", "PMAX", "0.0"), _LAG("PALA", "TP"), _S("WPITCH"))]),
    "WAER": ("PO=0.8 KA=0.01", "", [(("CONSTANTE", "INICIAL", dict(VALOR="PO")), _SUM("SUMA", "+-", ("GANANCIA", "KPALA", dict(K="KA"))), _S("WAEROT"))]),
    "WRAF": ("VBASE=12 VRAF=3 T1=2 TRAF=5", "", [(("FORTRAN", "RAFAGA", dict(
        ENTRADAS="", SALIDAS="S", CALCULO="S = VBASE\nIF (TIEMPO > T1 .AND. TIEMPO < T1 + TRAF) THEN\n   S = S + VRAF*(1.0 - COS(6.2831853*(TIEMPO - T1)/TRAF))/2.0\nEND IF")),
        _S("WVLCTY"))]),
    "WAUX": ("K=1 TW=5", "", [(_E("BSFREQ"), ("WASHOUT", "WO", dict(K="K", T="TW")), _S("WAUXSG"))]),
    "CARGA": ("KPF=1.5 KQF=-1", "", [
        (_E("BSFREQ", "FREC_P"), ("GANANCIA", "GANP", dict(K="KPF")), _SUM("UNO_P", "++", ("CONSTANTE", "CTE_P", dict(VALOR="1.0"))),
         ("PRODUCTO", "PORP", {}, _E("PESTATICA")), _S("PCARGA", INICIO="DIAGRAMA")),
        (_E("BSFREQ", "FREC_Q"), ("GANANCIA", "GANQ", dict(K="KQF")), _SUM("UNO_Q", "++", ("CONSTANTE", "CTE_Q", dict(VALOR="1.0"))),
         ("PRODUCTO", "PORQ", {}, _E("QESTATICA")), _S("QCARGA", INICIO="DIAGRAMA"))]),
    "IND": ("TM=0.05", "", [(_R("PEJE", "Potencia pedida"), _LAG("ACTIVA", "TM"), _S("PMOTOR")),
                            (_R("ADMITANCIA", "Potencia reactiva a 1 pu"), ("PRODUCTO", "POR1", {}, _E("VBARRA")), ("PRODUCTO", "POR2", {}, _E("VBARRA", "VBARRA_2")), _S("QMOTOR"))]),
    "SHUNT": ("KP=1 KI=20 T=0.02 BMAX=1 BMIN=-0.5", "", [(_R("VREF_S", "Tensión pedida"), _SUM("ERROR", "+-", _E("VBARRA")),
              _PI("PI1", "KP", "KI", "BMAX", "BMIN"), _LAG("TIRISTOR", "T"), _S("BSVC"))]),
    "FACTS": ("KP=1 KI=20 T=0.02 IMAX=0.5", "", [(_R("VREF_F", "Tensión pedida"), _SUM("ERROR", "+-", _E("VBARRA")),
              _PI("PI1", "KP", "KI", "IMAX", "-IMAX"), _LAG("INVERSOR", "T"), _S("IQFACTS"))]),
    "DC2": ("T=0.05", "", [
        (_R("PORDEN", "Potencia pedida"), _SUM("SUMA", "++", _E("DC2SIG")), _LAG("RECTIFICADOR", "T"), _S("P1")),
        (_R("QREC", "Reactiva del rectificador"), _S("Q1")),
        (_R("PINV", "Potencia del inversor"), _SUM("SUMA2", "+-", _E("DC2SIG", "DC2SIG_2")), _LAG("INVERSOR", "T"), _S("P2")),
        (_R("QINV", "Reactiva del inversor"), _S("Q2"))]),
    "MTDC": ("T=0.05", "", [f for n in (1, 2, 3) for f in (
        (_R("PREF%d" % n, "Potencia del conversor %d" % n), _LAG("LAG%d" % n, "T"), _S("P%d" % n)), (_R("QREF%d" % n, "Reactiva del conversor %d" % n), _S("Q%d" % n)))]),
    "VSC": ("T=0.02 KP=0.5 KI=10 QMAX=0.4", "", [
        (_R("PORDEN", "Potencia pedida"), _SUM("SUMA", "++", _E("VSCSIG")), _LAG("CONV1", "T"), _S("P1")),
        (_R("QREF1", "Reactiva del conversor 1"), _S("Q1")),
        (_R("PORDEN2", "Potencia del conversor 2"), _SUM("SUMA2", "+-", _E("VSCSIG", "VSCSIG_2")), _LAG("CONV2", "T"), _S("P2")),
        (_R("VREF2", "Tensión pedida en el conversor 2"), _SUM("ERROR", "-+", _E("VBARRA2")), _PI("PI1", "KP", "KI", "QMAX", "-QMAX"), _S("Q2"))]),
    "AUX": ("K=5 TW=3 LIM=0.1", "BARRA_F=1", [(("BARRA", "FREC", dict(MAGNITUD="FRECUENCIA", NUMERO="BARRA_F")), ("WASHOUT", "WO", dict(K="K", T="TW")),
            ("LIMITADOR", "TOPE", dict(VMAX="LIM", VMIN="-LIM")), _S("AUXILIAR"))]),
}
_PASO = """IF (%s) THEN
   IF (DESDE < 0.0) DESDE = TIEMPO
   IF (TIEMPO - DESDE >= TD - 0.5*DT .AND. HECHO == 0.0) THEN
      HECHO = 1.0
      CALL AVISA('%s')
      ! aca van las maniobras. Por ejemplo: BAT_DIST_BUS_TRIP,1234
   END IF
ELSE
   DESDE = -1.0
END IF"""


def _rele(d):
    q = CLASES[d.clase].equipo
    con, icon = [("UMBRAL", "0.8", "Umbral de subtensión (pu)"), ("TD", "0.05", "Temporizado (s)")], ""
    fuente = _E("VBARRA")
    if "I_RAMA" in _de(q):
        con[0], fuente = ("UMBRAL", "2.0", "Umbral de corriente (pu, base del sistema)"), _E("I_RAMA")
    elif not EQUIPOS[q].tiene_barra:
        icon, fuente = "BARRA_V=1", ("BARRA", "TENSION", dict(MAGNITUD="TENSION", NUMERO="BARRA_V"))
    sobre = fuente[1] == "I_RAMA"
    d.con = [FilaCon(n, v, "", t) for n, v, t in con]
    _icon(d, icon)
    _fila(d, 0, fuente, ("FORTRAN", "RELE", dict(ENTRADAS="X", SALIDAS="", MEMORIAS="DESDE, HECHO", CALCULO="", INICIO="DESDE = -1.0\nHECHO = 0.0",
                                                 PASO=_PASO % (("X > UMBRAL", "actua por sobrecorriente") if sobre else ("X < UMBRAL", "actua por subtension")))))


def _de(equipo):
    from .catalogo import ENTRADAS
    return {n for n, s in ENTRADAS.items() if equipo in s.equipos}


def _icon(d, texto):
    d.icon = [FilaIcon(*x.split("="), "Número de barra") for x in texto.split()]


def nombre(clase):
    return {"CARGA": "MODCBL", "RCAR": "RCARBL"}.get(clase, "MI" + clase)


def plantilla(clase, nom=None):
    d = Documento(nom or nombre(clase), clase)
    d.descripcion = CLASES[clase].descripcion
    if clase not in _DATOS:
        _rele(d)
        return d
    con, icon, filas = _DATOS[clase]
    d.con = [FilaCon(*x.split("=")) for x in con.split()]
    _icon(d, icon)
    for n, f in enumerate(filas):
        _fila(d, 16 * n, *f)
    if clase == "EXC":                     # tercera entrada del sumador
        x = d.componentes["ERROR"].x
        d.agregar("ENTRADA", x - 10, -7, "VOTHSG", SENAL="VOTHSG")
        d.conectar((x - 6, -7), (x, -7), _puerto(d, "ERROR", "E3"))
        d.con = [c for c in d.con if c.nombre != "TR"]
    elif clase == "COMP":                  # XC * Q
        x, y = d.componentes["CAIDA"].x, d.componentes["CAIDA"].y
        d.agregar("ENTRADA", x - 14, y - 1, "QELEC_MB", SENAL="QELEC_MB")
        d.agregar("CONSTANTE", x - 14, y + 4, "CTE_XC", VALOR="XC")
        d.conectar((x - 10, y - 1), (x - 3, y - 1))
        d.conectar((x - 11, y + 4), (x - 5, y + 4), (x - 5, y + 1), (x - 3, y + 1))
    elif clase == "WAER":
        x, y = d.componentes["KPALA"].x, d.componentes["KPALA"].y
        d.agregar("ENTRADA", x - 14, y, "WPITCH", SENAL="WPITCH")
        d.conectar((x - 10, y), (x - 3, y))
    elif clase == "LCFB":
        d.con = [c for c in d.con if c.nombre != "TP"]
    elif clase == "GEN":                   # amortiguamiento, ángulo y tensión interna
        x, r = d.componentes["BALANCE"].x, d.componentes["ROTOR"].x
        d.agregar("GANANCIA", x + 4, -9, "KD", K="D", espejo=True)
        d.conectar(_puerto(d, "KD", "S"), (x, -9), _puerto(d, "BALANCE", "E3"))
        s = _puerto(d, "ROTOR", "S")
        d.conectar((s[0] + 2, 0), (s[0] + 2, -9), _puerto(d, "KD", "E1"))
        d.agregar("INTEGRADOR", r, 14, "ANGULO", T="1/(360*F0)")
        d.conectar((s[0] + 2, 0), (s[0] + 2, 7), (r - 8, 7), (r - 8, 14), _puerto(d, "ANGULO", "E1"))
        d.agregar("SALIDA", r + 16, 14, "SDELTA", SENAL="DELTA")
        d.conectar(_puerto(d, "ANGULO", "S"), _puerto(d, "SDELTA", "E1"))
        d.agregar("REFERENCIA", 0, 22, "EINTERNA", DESCRIPCION="Tensión interna")
        d.agregar("SALIDA", 16, 22, "SEINT", SENAL="EINT")
        d.conectar((4, 22), (12, 22))
    d.ordenar_var()
    return d


# lo que necesita cada clase para que PSSE pueda correr el caso de prueba: clases de plantillas o registros estándar
_SEXS = "1 'SEXS' 1 0.1 10.0 100.0 0.05 0.0 5.0 /\n"
_DISPOSITIVO = {"DC2": "DC2", "MTDC": "MTDC", "VSC": "VSC", "FACTS": "FACTS", "SHUNT": "SHUNT", "IND": "IND"}


def acompanan(clase, tipo_aux="1"):
    """(registros .dyr estándar, clases de plantillas) que van junto al modelo que se prueba."""
    q = CLASES[clase].equipo
    if q in ("MAQ", "MAQP", "XMAQ"):
        return ("" if clase in ("EXC", "GOV", "XGOV", "GEN", "LCFB") else _SEXS) + (
            "1 'TGOV1' 1 0.05 0.5 1.0 0.0 2.0 7.0 0.0 /\n" if clase == "LCFB" else ""), ()
    if q == "EOL":
        return "", {"WGEN": (), "WPIT": ("WGEN", "WMEC"), "WAER": ("WGEN", "WMEC", "WPIT")}.get(clase, ("WGEN",))      # quien escribe lo que se lee
    if q == "AUX":
        return "", (caso.AUXILIAR[tipo_aux],)
    base = caso.base(q)
    return "", () if clase == base or base not in _DISPOSITIVO else (_DISPOSITIVO[base],)
