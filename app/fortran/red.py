"""Fortran que une el diagrama con la red: inyección de corriente de cada equipo y mediciones de barras y ramas.

INYECTA usa las variables S_ que dejan las salidas del diagrama. Corre en cada iteración de la red (T-ENTRY). Lo que PSSE ya representa del
equipo (carga estática, susceptancia inicial, fuente de la máquina de inducción) no se repite: sólo se suma la diferencia."""

_TENSION = """VT = {VOLT:%s}
VM = ABS(VT)
U = (1.0, 0.0)
IF (VM > 1.0E-4) U = VT / VM
"""
# por debajo de 0,5 pu la potencia pedida se da como corriente constante


def _corriente(p, q):
    """Corriente compleja que entra a la red, de una potencia (o corriente activa y reactiva) ya dividida por la tensión."""
    return "U * CMPLX(%s, -(%s))" % (p, q)


def inyecta(equipo, hay):
    """Cuerpo de INYECTA para las salidas `hay`, en plantillas."""
    v = "MAX(VM, 0.5)"
    eje = lambda pu, corriente, escala="": "S_%s / %s" % (pu, v) if pu in hay else "S_%s%s" % (corriente, escala) if corriente in hay else "0.0"
    if equipo in ("MAQ", "EOL"):
        t = _TENSION % "IB"
        if "EINT" in hay:
            t += """ANG = S_DELTA / 57.29578
C = S_EINT * CMPLX(COS(ANG), SIN(ANG)) * {MBASE} / {SBASE} / {ZSORCE} - VT * {MBASE} / {SBASE} / {ZSORCE}
{=ANGLE:S_DELTA}
"""
        else:
            t += "C = %s\n" % _corriente(eje("PGEN", "IPGEN", " * {MBASE} / {SBASE}"), eje("QGEN", "IQGEN", " * {MBASE} / {SBASE}"))
        return t + """{=ISORCE:C + VT * {MBASE} / {SBASE} / {ZSORCE}}
C = VT * CONJG(C)
{=PELEC:REAL(C)}
{=QELEC:AIMAG(C)}
{=ETERM:VM}
{=ECOMP:VM}
"""
    if equipo == "CARGA":
        return _TENSION % "IB" + "S = ESTATICA()\nP = %s\nQ = %s\n{=TPLOAD:P}\n{=TQLOAD:Q}\n" % (
            "S_PCARGA" if "PCARGA" in hay else "REAL(S)", "S_QCARGA" if "QCARGA" in hay else "AIMAG(S)") + \
            "{=CURNT:{CURNT:IB} - U * CONJG(CMPLX(P, Q) - S) / MAX(VM, 0.05):IB}\n"
    if equipo == "SHUNT":
        return _TENSION % "IB" + "Q = %s - {BSWICH:IX} * VM\n" % ("S_BSVC * VM" if "BSVC" in hay else "S_IQSVC") + "{=CURNT:{CURNT:IB} + U * CMPLX(0.0, -Q):IB}\n"
    if equipo == "FACTS":
        return _TENSION % "IB" + "{=CURNT:{CURNT:IB} + U * CMPLX(0.0, -(%s)):IB}\n" % eje("QFACTS", "IQFACTS")
    if equipo == "IND":
        return _TENSION % "IB" + """{=IMTPLOD:S_PMOTOR}
{=IMTQLOD:S_QMOTOR}
! PSSE deja una fuente Norton fija desde la conversion: se resta
C = -%s
C = C - (CMPLX({VAR:L}, {VAR:L+1}) - CMPLX({VAR:L+2}, {VAR:L+3}) * VT)
{=CURNT:{CURNT:IB} + C:IB}
""" % _corriente("S_PMOTOR / " + v, "S_QMOTOR / " + v)
    r = ""                                 # en las multiterminales, 36 no deja escribir PAC y QAC
    for n in range(1, 5):
        if "P%d" % n not in hay:
            continue
        ib = {"MTDC": "IT"}.get(equipo, "IB" if n == 1 else "IB2")
        if ib == "IT":
            r += "IT = {ACBUS:%d, IDC}\n" % n
        r += _TENSION % ib + "{=CURNT:{CURNT:%s} - %s:%s}\n" % (ib, _corriente("S_P%d / %s" % (n, v), "S_Q%d / %s" % (n, v)), ib)
        if equipo == "DC2":
            r += "{=PAC%s:S_P%d}\n{=QAC%s:S_Q%d}\n" % ("RI"[n - 1], n, "RI"[n - 1], n)
        elif equipo == "VSC":
            r += "{=VSCPAC:-S_P%d:%d, IDC}\n{=VSCQAC:-S_Q%d:%d, IDC}\n" % (n, n, n, n)
    return r


# antes de inicializar, en MODE 1
ARRANQUE = {
    "MAQ": """VT = {VOLT:IB}
C = VT * CONJG({ISORCE} - VT * {MBASE} / {SBASE} / {ZSORCE})
{=PELEC:REAL(C)}
{=QELEC:AIMAG(C)}
{=ETERM:ABS(VT)}
{=ECOMP:ABS(VT)}
""",
    "IND": """! fuente Norton que deja PSSE al convertir: detras de RA + j(XA + XM en paralelo con las jaulas)
VT = {VOLT:IB}
XC = DATO('X1')
IF (DATO('X2') > 0.0) XC = XC * DATO('X2') / (XC + DATO('X2'))
XC = 1.0 / (1.0 / DATO('XM') + 1.0 / (XC + DATO('X3')))
Y = {SBASE} * 0.0 + DATO('MBASE') / {SBASE} / CMPLX(DATO('RA'), DATO('XA') + XC)
S = CMPLX(DATO('P'), DATO('Q')) / {SBASE}
C = Y * VT - CONJG(S / VT)
{=VAR:REAL(C):L}
{=VAR:AIMAG(C):L+1}
{=VAR:REAL(Y):L+2}
{=VAR:AIMAG(Y):L+3}
{=VAR:REAL(S):L+4}
{=VAR:AIMAG(S):L+5}
"""}
ARRANQUE["EOL"] = ARRANQUE["MAQ"]
ARRANQUE["IND"] = ARRANQUE["IND"].replace("{SBASE} * 0.0 + ", "")
RESERVA = {"IND": (("NORTON_R", "Fuente fija de PSSE, parte real"), ("NORTON_I", "Fuente fija de PSSE, parte imaginaria"),
                   ("ADMIT_G", "Admitancia de la fuente, conductancia"), ("ADMIT_B", "Admitancia de la fuente, susceptancia"),
                   ("P_INICIAL", "Potencia activa inicial (pu)"), ("Q_INICIAL", "Potencia reactiva inicial (pu)")),
           "AUX": (("SALIDA_AUX", "Salida del modelo: PSSE la toma de esta VAR"),)}

DATO = """
REAL FUNCTION DATO(QUE)
   CHARACTER(LEN=*), INTENT(IN) :: QUE
   REAL :: R
   INTEGER :: IE
   R = 0.0
   CALL INDDT1(NUMBUS(ABS(IB)), {#ID}, QUE, R, IE)
   DATO = R
END FUNCTION DATO
"""
ESTATICA = """
COMPLEX FUNCTION ESTATICA()
   ! carga estatica que PSSE ya representa, a la tension actual
   REAL :: VM, T
   COMPLEX :: S
   VM = ABS({VOLT:IB})
   T = 1.0
   IF (VM < 0.7) T = CNSTPQ(VM)
   S = T * {CLODFR:1, LD}
   T = 1.0
   IF (VM < 0.5) T = CNSTCR(VM)
   S = S + T * VM * {CLODFR:2, LD}
   ESTATICA = S + VM * VM * CONJG({CLODFR:3, LD})
END FUNCTION ESTATICA
"""
FLUJO = """
REAL FUNCTION FLUJO(QUE, DESDE, HASTA, ID)
   ! 1 MW, 2 Mvar, 3 MVA, 4 corriente (pu), 5 y 6 resistencia y reactancia aparentes (pu). Con la rama abierta da cero, y 9999 la impedancia
   INTEGER, INTENT(IN) :: QUE, DESDE, HASTA
   CHARACTER(LEN=*), INTENT(IN) :: ID
   CHARACTER(LEN=2) :: CK
   COMPLEX :: S, V, Z
   INTEGER :: IX, IE
   CK = ID
   S = (0.0, 0.0)
   CALL BRNFLO(DESDE, HASTA, CK, S, IE)
   IF (IE /= 0) S = (0.0, 0.0)
   FLUJO = 0.0
   IF (QUE == 1) FLUJO = REAL(S)
   IF (QUE == 2) FLUJO = AIMAG(S)
   IF (QUE == 3) FLUJO = ABS(S)
   IF (QUE < 4) RETURN
   IX = 0
   CALL BSSQNC(DESDE, IX)
   IF (IX <= 0) RETURN
   V = {VOLT:IX}
   IF (QUE == 4) THEN
      IF (ABS(V) > 1.0E-4) FLUJO = ABS(S) / {SBASE} / ABS(V)
      RETURN
   END IF
   FLUJO = 9999.0
   IF (ABS(S) < 1.0E-3) RETURN
   Z = V * CONJG(V) / CONJG(S / {SBASE})
   FLUJO = REAL(Z)
   IF (QUE == 6) FLUJO = AIMAG(Z)
END FUNCTION FLUJO
"""
CIRCUITO = """
CHARACTER(LEN=2) FUNCTION CIRCUITO(N)
   ! identificador de una rama dado como numero en un ICON
   INTEGER, INTENT(IN) :: N
   CIRCUITO = '  '
   IF (N < 10) THEN
      WRITE(CIRCUITO, '(I1)') MAX(N, 0)
   ELSE
      WRITE(CIRCUITO, '(I2)') MIN(N, 99)
   END IF
END FUNCTION CIRCUITO
"""
EN_BARRA = """
REAL FUNCTION EN_BARRA(QUE, NB)
   ! 1 tension (pu), 2 desvio de frecuencia (pu), 3 angulo (grados). Si la barra no existe, da cero
   INTEGER, INTENT(IN) :: QUE, NB
   INTEGER :: IX
   EN_BARRA = 0.0
   IX = 0
   CALL BSSQNC(NB, IX)
   IF (IX <= 0) RETURN
   IF (QUE == 1) EN_BARRA = ABS({VOLT:IX})
   IF (QUE == 2) EN_BARRA = {BSFREQ:IX}
   IF (QUE == 3 .AND. ABS({VOLT:IX}) > 1.0E-6) EN_BARRA = 57.29578 * ATAN2(AIMAG({VOLT:IX}), REAL({VOLT:IX}))
END FUNCTION EN_BARRA
"""
FUNCIONES = {"ESTATICA": ESTATICA, "FLUJO": FLUJO, "CIRCUITO": CIRCUITO, "EN_BARRA": EN_BARRA, "DATO": DATO}
MAGNITUD_BARRA = {"TENSION": 1, "FRECUENCIA": 2, "ANGULO": 3}
MAGNITUD_RAMA = {"P": 1, "Q": 2, "S": 3, "I": 4, "R": 5, "X": 6}
