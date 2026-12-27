"""Modelos de ejemplo armados por código, usados en las pruebas."""
from app.nucleo import Documento, FilaCon, FilaIcon


def cadena(doc, *ids):
    """Une en serie los puertos de salida y E1 de componentes ya ubicados."""
    for a, b in zip(ids, ids[1:]):
        unir(doc, a, "S", b, "E1")


def unir(doc, a, pa, b, pb, *medio):
    p = {q.nombre: (q.x, q.y) for q in doc.componentes[a].puertos()}[pa]
    q = {q.nombre: (q.x, q.y) for q in doc.componentes[b].puertos()}[pb]
    return doc.conectar(p, *medio, q)


def sexs(nombre="MISEXS"):
    """SEXS de PSSE: (VREF + VOTHSG - ECOMP) -> (1+sTA)/(1+sTB) -> K/(1+sTE) con límites -> EFD"""
    d = Documento(nombre, "EXC")
    d.descripcion = "Excitacion simplificada, igual al SEXS estandar"
    d.con = [FilaCon("TA_TB", "0.1", "", "Relación TA/TB"), FilaCon("TB", "10.0", "s", "Tiempo de retardo"),
             FilaCon("KA", "100.0", "", "Ganancia"), FilaCon("TE", "0.05", "s", "Tiempo de la excitatriz"),
             FilaCon("EMIN", "0.0", "pu", "Límite inferior"), FilaCon("EMAX", "5.0", "pu", "Límite superior")]
    d.agregar("ENTRADA", 0, 0, "VREF", SENAL="VREF")
    d.agregar("ENTRADA", 0, 8, "VC", SENAL="ECOMP")
    d.agregar("ENTRADA", 0, -8, "VS", SENAL="VOTHSG")
    d.agregar("SUMADOR", 10, 0, "SUM1", SIGNOS="+-+")
    d.agregar("ADELANTO", 26, 0, "LDLG1", K="1.0", T1="TA_TB*TB", T2="TB")
    d.agregar("RETARDO", 40, 0, "LAG1", K="KA", T="TE", LIMITES="SI", VMAX="EMAX", VMIN="EMIN")
    d.agregar("SALIDA", 53, 0, "EFD1", SENAL="EFD")
    d.agregar("SCOPE", 18, 0, "ERROR1", DESCRIPCION="Error de tensión")
    cadena(d, "VREF", "SUM1", "LDLG1", "LAG1", "EFD1")
    unir(d, "VC", "S", "SUM1", "E2", (10, 8))
    unir(d, "VS", "S", "SUM1", "E3", (10, -8))
    return d


def avr_con_lazo(nombre="AVRLAZO"):
    """PI + excitatriz con realimentación de lazo (KE), washout estabilizador, compuerta con VUEL y selector por ICON."""
    d = Documento(nombre, "EXC")
    d.con = [FilaCon("KP", "50.0"), FilaCon("KI", "20.0"), FilaCon("VRMAX", "8.0"), FilaCon("VRMIN", "-8.0"),
             FilaCon("TE", "0.5", "s"), FilaCon("KE", "1.0"), FilaCon("KF", "0.02"), FilaCon("TF", "1.0", "s"),
             FilaCon("TR", "0.02", "s")]
    d.icon = [FilaIcon("USAR", "0", "0: con estabilizador")]
    a = d.agregar
    a("ENTRADA", 0, 10, "VT", SENAL="ETERM")
    a("RETARDO", 12, 10, "FILTRO", K="1.0", T="TR")
    a("ENTRADA", 0, 0, "VREF", SENAL="VREF")
    a("SUMADOR", 22, 0, "SUMA", SIGNOS="+--")
    a("PI", 34, 0, "REG", KP="KP", KI="KI", LIMITES="SI", VMAX="VRMAX", VMIN="VRMIN")
    a("SUMADOR", 44, 0, "SUME", SIGNOS="+-")
    a("INTEGRADOR", 54, 0, "EXCIT", T="TE")
    a("SALIDA", 70, 0, "EFD1", SENAL="EFD")
    a("GANANCIA", 54, 12, "KEFD", K="KE", espejo=True)
    a("WASHOUT", 46, -14, "ESTAB", K="KF", T="TF", espejo=True)
    a("CONSTANTE", 46, -20, "NADA", VALOR="0.0", espejo=True)
    a("SELECTOR", 32, -15, "SEL", ICON="USAR", espejo=True)
    a("REFERENCIA", 0, 30, "PROPIA", DESCRIPCION="Referencia de prueba")
    a("ENTRADA", 0, 36, "P", SENAL="PELEC_MB")
    a("SUMADOR", 12, 30, "RESTA", SIGNOS="+-")
    a("INTEGRADOR", 22, 30, "INTP", T="5.0", LIMITES="SI", VMAX="1.0", VMIN="-1.0")
    a("SCOPE", 29, 30, "X", DESCRIPCION="Integral de P")
    a("SCOPE", 27, 0, "ERR", DESCRIPCION="Entrada del regulador")
    a("SCOPE", 40, 0, "VR", DESCRIPCION="Salida del regulador")
    a("SCOPE", 60, 0, "EFDX", DESCRIPCION="Campo")
    a("SCOPE", 38, -14, "REAL", DESCRIPCION="Realimentación")
    cadena(d, "VT", "FILTRO")
    cadena(d, "VREF", "SUMA", "REG", "SUME", "EXCIT", "EFD1")
    unir(d, "FILTRO", "S", "SUMA", "E2", (22, 10))
    unir(d, "KEFD", "S", "SUME", "E2", (44, 12))
    d.conectar((62, 0), (62, 12), (57, 12))
    d.conectar((62, 0), (62, -14), (50, -14))
    unir(d, "ESTAB", "S", "SEL", "E2")
    unir(d, "NADA", "S", "SEL", "E1", (40, -20), (40, -16))
    unir(d, "SEL", "S", "SUMA", "E3", (22, -15))
    unir(d, "PROPIA", "S", "RESTA", "E1")
    unir(d, "P", "S", "RESTA", "E2", (12, 36))
    unir(d, "RESTA", "S", "INTP", "E1")
    d.conectar((26, 30), (29, 30))
    return d


def uno_de_cada(nombre="TODOS"):
    """Todos los bloques del catálogo, con y sin límites, en un estabilizador."""
    from app.catalogo import BLOQUES
    d = Documento(nombre, "STAB")
    d.icon = [FilaIcon("MODO", "1", "")]
    d.con = [FilaCon("C%d" % n, "0.5") for n in range(1, 8)]
    d.agregar("ENTRADA", 0, 0, "W", SENAL="SPEED")
    d.agregar("CONSTANTE", 0, 4, "UNO", VALOR="C1+C2*(C3-C4)/C5**2")
    d.agregar("ETIQUETA", 20, 0, "ETW", NOMBRE="W")
    d.conectar((4, 0), (20, 0))
    d.agregar("WASHOUT", 30, 0, "WO", K="C6", T="C7")
    d.agregar("ETIQUETA", 26, 0, "ETW2", NOMBRE="W")
    ant, x = "WO", 44
    for tipo, b in BLOQUES.items():
        if b.familia in ("Señales", "Propios", "Digitales", "Notas") or tipo in ("INTEGRADOR", "WASHOUT", "PI", "PID"):
            continue
        for lim in (("NO", "SI") if b.limitable else (None,)):
            kw = {"LIMITES": lim} if lim else {}
            if tipo == "SELECTOR":
                kw["ICON"] = "MODO"
            c = d.agregar(tipo, x, 0, **kw)
            unir(d, ant, "S", c.id, "E1")
            if len(c.bloque.puertos(c.params)) == 3:
                n = d.agregar("CONSTANTE", x - 6, 10, VALOR="1.0")
                unir(d, n.id, "S", c.id, "E2", (x - 3, 10))
            ant, x = c.id, x + 14
    d.agregar("SALIDA", x, 0, "SALE", SENAL="VOTHSG")
    unir(d, ant, "S", "SALE", "E1")
    d.agregar("NOTA", 0, -20, TEXTO="Nota con C1, 'comillas', {llaves}\ny otro renglón ! con acento")
    y = 40
    for tipo, lim, sale in (("INTEGRADOR", "SI", None), ("PI", "NO", "EFD"), ("PI", "SI", None),
                            ("PID", "NO", "PMECH"), ("PID", "SI", None)):
        r = d.agregar("REFERENCIA", 0, y)
        q = d.agregar("CONSTANTE", 0, y + 6, VALOR="0.3")
        s = d.agregar("SUMADOR", 12, y, SIGNOS="+-")
        i = d.agregar(tipo, 24, y, LIMITES=lim)
        v = d.agregar("SALIDA", 44, y, SENAL=sale) if sale else d.agregar("SCOPE", 40, y)
        cadena(d, r.id, s.id, i.id, v.id)
        unir(d, q.id, "S", s.id, "E2", (12, y + 6))
        y += 12
    return d


def tgov1(nombre="MITGOV"):
    """TGOV1: (GREF - dw)/R -> 1/(1+sT1) con límites -> (1+sT2)/(1+sT3) - Dt dw"""
    d = Documento(nombre, "GOV")
    d.con = [FilaCon("R", "0.05"), FilaCon("T1", "0.5"), FilaCon("VMAX", "1.0"), FilaCon("VMIN", "0.0"),
             FilaCon("T2", "2.1"), FilaCon("T3", "7.0"), FilaCon("DT", "0.2")]
    a = d.agregar
    a("ENTRADA", 0, 0, "GREF", SENAL="GREF")
    a("ENTRADA", 0, 14, "DW", SENAL="SPEED")
    a("SUMADOR", 18, 0, "SUM1", SIGNOS="+-")
    a("RETARDO", 28, 0, "VALVULA", K="1/R", T="T1", LIMITES="SI", VMAX="VMAX", VMIN="VMIN")
    a("ADELANTO", 40, 0, "TURBINA", K="1", T1="T2", T2="T3")
    a("GANANCIA", 40, 20, "AMORT", K="DT")
    a("SUMADOR", 52, 0, "SUM2", SIGNOS="+-")
    a("SALIDA", 62, 0, "PM", SENAL="PMECH")
    cadena(d, "GREF", "SUM1", "VALVULA", "TURBINA", "SUM2", "PM")
    unir(d, "DW", "S", "SUM1", "E2", (18, 14))
    d.conectar((5, 14), (5, 20), (37, 20))
    unir(d, "AMORT", "S", "SUM2", "E2", (52, 20))
    return d


def ieeet1(nombre="MIIEEET1"):
    """IEEET1 sin saturación. La excitatriz 1/(KE+sTE) va como primer orden: corta el lazo con ganancia distinta de 1."""
    d = Documento(nombre, "EXC")
    d.con = [FilaCon(n, v) for n, v in (("TR", "0.02"), ("KA", "50.0"), ("TA", "0.05"), ("VRMAX", "6.0"), ("VRMIN", "-6.0"),
                                        ("KE", "0.5"), ("TE", "0.4"), ("KF", "0.05"), ("TF", "1.0"))]
    a = d.agregar
    a("ENTRADA", 0, 0, "VREF", SENAL="VREF")
    a("ENTRADA", 0, 10, "VC", SENAL="ECOMP")
    a("RETARDO", 12, 10, "FILTRO", K="1", T="TR")
    a("SUMADOR", 22, 0, "SUM1", SIGNOS="+--")
    a("RETARDO", 32, 0, "REG", K="KA", T="TA", LIMITES="SI", VMAX="VRMAX", VMIN="VRMIN")
    a("RETARDO", 46, 0, "EXCIT", K="1/KE", T="TE/KE")
    a("WASHOUT", 40, -12, "ESTAB", K="KF", T="TF", espejo=True)
    a("SALIDA", 60, 0, "EFD1", SENAL="EFD")
    cadena(d, "VC", "FILTRO")
    cadena(d, "VREF", "SUM1", "REG", "EXCIT", "EFD1")
    unir(d, "FILTRO", "S", "SUM1", "E2", (22, 10))
    d.conectar((53, 0), (53, -12), (44, -12))
    unir(d, "ESTAB", "S", "SUM1", "E3", (22, -12))
    return d


def avr_pid(nombre="AVRPID"):
    """AVR con PID limitado y excitatriz de primer orden."""
    d = Documento(nombre, "EXC")
    d.con = [FilaCon("KP", "40.0"), FilaCon("KI", "10.0"), FilaCon("KD", "5.0"), FilaCon("TD", "0.05")]
    d.agregar("ENTRADA", 0, 0, "VREF", SENAL="VREF")
    d.agregar("ENTRADA", 0, 8, "VT", SENAL="ETERM")
    d.agregar("SUMADOR", 12, 0, "SUM1", SIGNOS="+-")
    d.agregar("PID", 24, 0, "REG", KP="KP", KI="KI", KD="KD", TD="TD", LIMITES="SI", VMAX="6.0", VMIN="0.0")
    d.agregar("RETARDO", 38, 0, "EXCIT", K="1.0", T="0.3")
    d.agregar("SALIDA", 52, 0, "EFD1", SENAL="EFD")
    d.agregar("SCOPE", 17, 0, "ERR")
    d.agregar("SCOPE", 31, 0, "VR")
    cadena(d, "VREF", "SUM1", "REG", "EXCIT", "EFD1")
    unir(d, "VT", "S", "SUM1", "E2", (12, 8))
    return d


def ieeet1_sat(nombre="MIIEEET1S"):
    """IEEET1 completo: excitatriz con integrador y realimentación KE*EFD + EFD*SE(EFD)."""
    d = Documento(nombre, "EXC")
    d.descripcion = "IEEE tipo 1 con saturacion de la excitatriz"
    d.con = [FilaCon(n, v) for n, v in (("TR", "0.02"), ("KA", "50.0"), ("TA", "0.05"), ("VRMAX", "6.0"), ("VRMIN", "-6.0"),
                                        ("KE", "0.5"), ("TE", "0.4"), ("KF", "0.05"), ("TF", "1.0"),
                                        ("E1", "2.0"), ("SE1", "0.1"), ("E2", "3.0"), ("SE2", "0.3"))]
    a = d.agregar
    a("ENTRADA", 0, 0, "VREF", SENAL="VREF")
    a("ENTRADA", 0, 10, "VC", SENAL="ECOMP")
    a("RETARDO", 12, 10, "FILTRO", K="1", T="TR")
    a("SUMADOR", 22, 0, "SUM1", SIGNOS="+--")
    a("RETARDO", 32, 0, "REG", K="KA", T="TA", LIMITES="SI", VMAX="VRMAX", VMIN="VRMIN")
    a("SUMADOR", 44, 0, "SUM2", SIGNOS="+--")
    a("INTEGRADOR", 54, 0, "EXCIT", T="TE")
    a("GANANCIA", 54, 10, "GKE", K="KE", espejo=True)
    a("SATURACION", 54, 18, "SAT", E1="E1", SE1="SE1", E2="E2", SE2="SE2", espejo=True)
    a("WASHOUT", 40, -12, "ESTAB", K="KF", T="TF", espejo=True)
    a("SALIDA", 70, 0, "EFD1", SENAL="EFD")
    cadena(d, "VC", "FILTRO")
    cadena(d, "VREF", "SUM1", "REG", "SUM2", "EXCIT", "EFD1")
    unir(d, "FILTRO", "S", "SUM1", "E2", (22, 10))
    d.conectar((62, 0), (62, 10), (57, 10))
    d.conectar((62, 10), (62, 18), (58, 18))
    unir(d, "GKE", "S", "SUM2", "E2", (44, 10))
    unir(d, "SAT", "S", "SUM2", "E3", (40, 18), (40, -6), (44, -6))
    d.conectar((62, 0), (62, -12), (44, -12))
    unir(d, "ESTAB", "S", "SUM1", "E3", (22, -12))
    return d


TABLA_GOV = ((0.0, 0.0), (0.4, 0.2), (0.7, 0.75), (1.0, 1.0))
CURVAS_GOV = (("EXPONENCIAL", "E*SE", 1.0, 1.0, 1.2, 1.1), ("POTENCIA", "SE", 1.0, 1.0, 1.2, 1.25),
              ("CUADRATICA", "E*SE", 0.8, 1.0, 1.0, 1.4))


def gov_curvas(nombre="GOVCURVA"):
    """Una tabla y las tres saturaciones en serie, para comparar cada curva y su inversa con cuentas propias."""
    d = Documento(nombre, "GOV")
    a = d.agregar
    a("ENTRADA", 0, 0, "GREF", SENAL="GREF")
    a("ENTRADA", 0, 10, "DW", SENAL="SPEED")
    a("SUMADOR", 12, 0, "SUM1", SIGNOS="+-")
    a("RETARDO", 22, 0, "VALVULA", K="2.0", T="0.5")
    for n, (x, y) in enumerate(TABLA_GOV, 1):
        d.con += [FilaCon("X%d" % n, str(x)), FilaCon("Y%d" % n, str(y))]
    a("TABLA", 36, 0, "T1", PUNTOS="; ".join("X%d,Y%d" % (n, n) for n in range(1, len(TABLA_GOV) + 1)))
    ids = ["GREF", "SUM1", "VALVULA", "T1"]
    for n, (f, s, e1, s1, e2, s2) in enumerate(CURVAS_GOV):
        a("SATURACION", 50 + 14 * n, 0, "S%d" % (n + 1), FORMA=f, SALE=s, E1=e1, SE1=s1, E2=e2, SE2=s2)
        ids.append("S%d" % (n + 1))
    a("SALIDA", 94, 0, "PM", SENAL="PMECH")
    cadena(d, *(ids + ["PM"]))
    unir(d, "DW", "S", "SUM1", "E2", (12, 10))
    for n, x in enumerate((28, 42, 56, 70, 85)):
        a("SCOPE", x, 0, "Z%d" % n)
    return d


PASO_RELE = """! arranca al pasar el umbral y actúa al cumplirse el tiempo
IF (V > VMAX) THEN
   IF (DESDE < 0.0) DESDE = TIEMPO
   IF (TIEMPO - DESDE >= TD - 0.5*DT .AND. HECHO == 0.0) THEN
      CALL AVISA('actua por sobretension')
      %s
      HECHO = 1.0
   END IF
ELSE
   DESDE = -1.0
END IF"""


def rele(nombre="RELE59", clase="REL", accion="BAT_DIST_MACHINE_TRIP,1,'2'", vmax="1.05", td="0.1"):
    """Sobretensión con temporizado y una maniobra, escrita por el usuario. Con clase STAB corre en MODE 3."""
    d = Documento(nombre, clase)
    d.descripcion = "Sobretension con temporizado"
    d.con = [FilaCon("VMAX", vmax, "pu", "Umbral"), FilaCon("TD", td, "s", "Temporizado")]
    d.agregar("ENTRADA", 0, 0, "VT", SENAL="ETERM")
    d.agregar("FORTRAN", 16, 0, "LOGICA", ENTRADAS="V", SALIDAS="", MEMORIAS="DESDE, HECHO", CALCULO="",
              INICIO="DESDE = -1.0\nHECHO = 0.0", PASO=PASO_RELE % accion)
    cadena_v = {q.nombre: (q.x, q.y) for q in d.componentes["LOGICA"].puertos()}["V"]
    d.conectar((4, 0), cadena_v)
    return d


def propio(nombre="PROPIOAV"):
    """SEXS con el adelanto-retardo y la ganancia escritos por el usuario: integra con una memoria, función propia e inversa."""
    d = sexs(nombre)
    for i in ("LDLG1",):
        d.borrar([i])
    d.agregar("FORTRAN", 26, 0, "GAN2", ENTRADAS="E", SALIDAS="Y", CALCULO="Y = DOBLE(E)/2.0", INVERSA="E = Y",
              SUBPROGRAMAS="REAL FUNCTION DOBLE(X)\n   REAL, INTENT(IN) :: X\n   DOBLE = X + X\nEND FUNCTION DOBLE")
    d.con = [f for f in d.con if f.nombre not in ("TA_TB", "TB")]
    d.conectar((12, 0), (20, 0))
    d.conectar((32, 0), (36, 0))
    d.borrar([i for i, c in d.cables.items() if c.puntos in ([(12, 0), (22, 0)], [(30, 0), (36, 0)])])
    return d


def en_bloque(nombre="ENBLOQUE"):
    """IEEET1 con la excitatriz y su saturación en un bloque, y ese bloque con el regulador adentro de otro."""
    from app.nucleo.convertir import convertir
    d = ieeet1_sat(nombre)
    a = convertir(d, {"SUM2", "EXCIT", "GKE", "SAT"}, "EXCITATRIZ", "Excitatriz con saturación")
    convertir(d, {a.id, "REG", "ESTAB"}, "LAZO")
    return d


def gov_en_bloque(nombre="GOVBLOQ"):
    """TGOV1 con la válvula, que tiene límites y una cuenta (1/R) como parámetros, en un bloque adentro de otro."""
    from app.nucleo.convertir import convertir
    d = tgov1(nombre)
    b = convertir(d, {"VALVULA"}, "ORDEN1")
    convertir(d, {"SUM1", b.id}, "MANDO")
    return d


def con_mediciones(nombre="MIMED"):
    """Estabilizador con la frecuencia de otra barra y la potencia de una rama."""
    d = Documento(nombre, "STAB")
    d.icon = [FilaIcon("BF", "4021", "Barra"), FilaIcon("DE", "4021", "Desde"), FilaIcon("HA", "4022", "Hasta")]
    d.con = [FilaCon("KF", "2.0"), FilaCon("KP", "0.0001")]
    d.agregar("BARRA", 0, 0, "FREC", MAGNITUD="FRECUENCIA", NUMERO="BF")
    d.agregar("RAMA", 0, 20, "POT", MAGNITUD="P", DESDE="DE", HASTA="HA", CIRCUITO="1")
    d.agregar("GANANCIA", 14, 0, "G1", K="KF")
    d.agregar("WASHOUT", 14, 20, "WO", K="KP", T="3.0")
    d.agregar("SUMADOR", 28, 0, "SUMA", SIGNOS="++")
    d.agregar("SALIDA", 40, 0, "SALE", SENAL="VOTHSG")
    unir(d, "FREC", "S", "G1", "E1")
    unir(d, "POT", "S", "WO", "E1")
    unir(d, "G1", "S", "SUMA", "E1")
    unir(d, "WO", "S", "SUMA", "E2", (28, 20))
    unir(d, "SUMA", "S", "SALE", "E1")
    d.ordenar_var()
    return d


ONDA = """SET = 0.0
RESET = 0.0
%s"""


def timers(nombre="TIMERS", clase="OBAR", set_=(), reset=(), pt="PT"):
    """Los cinco temporizadores con las mismas señales, armadas con ventanas de tiempo (desde, hasta), y uno que se borra solo con su Q."""
    from app.catalogo import TIMERS
    d = Documento(nombre, clase)
    d.con = [FilaCon("PT", "0.3", "s", "Tiempo")]
    d.agregar("FORTRAN", 0, 0, "ONDA", ENTRADAS="", SALIDAS="SET, RESET", CALCULO=ONDA % "\n".join(
        "IF (TIEMPO > %.4f .AND. TIEMPO < %.4f) %s = 1.0" % (a - 0.002, b - 0.002, n) for n, q in (("SET", set_), ("RESET", reset)) for a, b in q))
    for n, dy in (("SET", 0), ("RESET", 0)):
        p = next(x for x in d.componentes["ONDA"].puertos() if x.nombre == n)
        d.agregar("ETIQUETA", p.x, p.y, "E_" + n, NOMBRE=n)
        d.agregar("SCOPE", p.x, p.y, "V_" + n)
    for i, t in enumerate(list(TIMERS) + ["SOLO"]):
        y = 10 * (i + 1)
        c = d.agregar("TIMER", 0, y, t, TIPO="TON" if t == "SOLO" else t, PT=pt)
        for p in c.puertos():
            if p.sentido == "S":
                d.agregar("SCOPE", p.x, p.y, "%s_%s" % (p.nombre, t))
                if t == "SOLO" and p.nombre == "Q":
                    d.agregar("ETIQUETA", p.x, p.y, "E_Q", NOMBRE="VUELVE")
            else:
                d.agregar("ETIQUETA", p.x, p.y, "E_%s_%s" % (p.nombre, t), NOMBRE="VUELVE" if (t, p.nombre) == ("SOLO", "RESET") else p.nombre)
    d.ordenar_var()
    return d


def digital(nombre="DIGITAL", clase="OBAR"):
    """Enteros, reales y textos por los cables, las conversiones y los mensajes."""
    d = Documento(nombre, clase)
    d.con = [FilaCon("IMAX", "720.5", "A", "Umbral")]
    d.icon = [FilaIcon("NBAR", "4021", "Barra"), FilaIcon("CK", "'A1'", "Circuito")]

    def une(red, **de):
        """Etiqueta con ese nombre en cada bloque=puerto."""
        for b, p in de.items():
            q = next(x for x in d.componentes[b].puertos() if x.nombre == p)
            d.agregar("ETIQUETA", q.x, q.y, "E_%s_%s" % (b, p), NOMBRE=red)
    a = d.agregar
    a("FORTRAN", 0, 0, "ONDA", ENTRADAS="", SALIDAS="X, ACT", CALCULO="X = 10.0*TIEMPO - 7.3\nACT = MERGE(1.0, 0.0, TIEMPO > 0.4975 .AND. TIEMPO < 1.4975)")
    for i, m in enumerate(("REDONDEA", "TRUNCA", "ABAJO", "ARRIBA")):
        a("A_ENTERO", 20, 6 * i, "N_" + m, MODO=m)
        a("SCOPE", 23, 6 * i, "V_" + m)
    a("A_REAL", 40, 0, "VUELVE")
    a("SCOPE", 43, 0, "V_REAL")
    a("CONSTANTE", 0, 40, "BAR", VALOR="NBAR")
    a("CONSTANTE", 0, 44, "TRES", VALOR="3", TIPO="ENTERO")
    a("CONSTANTE", 0, 48, "CIR", VALOR="CK")
    a("CONSTANTE", 0, 52, "BREAL", VALOR="NBAR", TIPO="REAL")
    a("SUMADOR", 20, 40, "SUMA", SIGNOS="+-")
    a("SCOPE", 22, 40, "V_SUMA")
    a("SCOPE", 3, 52, "V_BREAL")
    a("FORTRAN", 40, 40, "CUENTA", ENTRADAS="N, P", SALIDAS="MITAD", MEMORIAS="VECES", ENTEROS="N, MITAD, VECES", CALCULO="MITAD = N/2 + P*VECES",
      INICIO="VECES = 0", PASO="VECES = MERGE(VECES + 1, VECES, VECES < 5)")
    a("SCOPE", 46, 40, "V_MITAD")
    a("MENSAJE", 70, 0, "SUBE", ENTRADAS="X, N, CKT", FORMATO="Corriente {X:.2} A, umbral {IMAX}; N={N}, barra {NBAR}, 'ckt' {CKT} en {BARRA}, t {TIEMPO:.1f}")
    a("MENSAJE", 70, 20, "CAMBIO", ENTRADAS="", CUANDO="CAMBIA", FORMATO="cambio")
    a("MENSAJE", 70, 30, "SIEMPRE", ENTRADAS="", CUANDO="MIENTRAS", FORMATO="sigue y sigue con un texto bastante largo que no entra en un solo renglon del registro de PSSE, asi que se parte")
    une("X", ONDA="X", SUBE="X", **{"N_" + m: "E1" for m in ("REDONDEA", "TRUNCA", "ABAJO", "ARRIBA")})
    une("ACT", ONDA="ACT", CAMBIO="ACTIVA", SIEMPRE="ACTIVA")
    d.agregar("ETIQUETA", *next((x.x, x.y) for x in d.componentes["SUBE"].puertos() if x.nombre == "ACTIVA"), "E_SUBE_ACT", NOMBRE="ACT")
    une("NR", N_REDONDEA="S", VUELVE="E1", SUMA="E1", CUENTA="N")
    d.agregar("ETIQUETA", *next((x.x, x.y) for x in d.componentes["SUBE"].puertos() if x.nombre == "N"), "E_SUBE_N", NOMBRE="NR")
    une("TRES", TRES="S", SUMA="E2", CUENTA="P")
    une("CIR", CIR="S", SUBE="CKT")
    d.agregar("SCOPE", 3, 40, "V_BAR")
    d.ordenar_var()
    return d
