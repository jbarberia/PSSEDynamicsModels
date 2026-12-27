"""Temporizador como los de un PLC: SET, RESET, Q y ET, con el tiempo PT. Se genera como un bloque de Fortran con memorias.

Las salidas miran las entradas del momento, así un RESET (o un SET que cae) justo al cumplirse el tiempo ya no da Q. Las memorias cambian una
vez por paso. Una entrada que depende de la propia salida (Q -> RESET) actúa recién sobre las memorias, al final del paso: Q dura un paso y
el siguiente vuelve a empezar. Eso es `lentas`."""
from types import SimpleNamespace

# ACT: 0 quieto, 1 en marcha (en TOF, 1 con SET y 2 contando). INI: cuándo arrancó
_CALCULO = {
    "TON": "IF (.NOT. S .OR. R) E = 0.0\nQ = MERGE(1.0, 0.0, S .AND. .NOT. R .AND. E >= FIN)",
    "TOF": "IF (S .OR. R .OR. ACT < 1.5) E = 0.0\nQ = MERGE(1.0, 0.0, .NOT. R .AND. (S .OR. ACT > 0.5 .AND. E < FIN))",
    "TP": "IF (R) E = 0.0\nQ = MERGE(1.0, 0.0, .NOT. R .AND. (ACT > 0.5 .OR. S .AND. ANT < 0.5) .AND. E < FIN)",
    "TONR": "E = MERGE(0.0, E + ACU, R)\nQ = MERGE(1.0, 0.0, .NOT. R .AND. (S .OR. E > 0.0) .AND. E >= FIN)",
    "PULSO": "IF (R) E = 0.0\nQ = MERGE(1.0, 0.0, .NOT. R .AND. (S .OR. ACT > 0.5) .AND. E >= FIN)"}
_PASO = {
    "TON": """IF (RESET > 0.5 .OR. SET <= 0.5) THEN
   ACT = 0.0
ELSE IF (ACT < 0.5) THEN
   ACT = 1.0
   INI = TIEMPO
END IF""",
    "TOF": """IF (RESET > 0.5) THEN
   ACT = 0.0
ELSE IF (SET > 0.5) THEN
   ACT = 1.0
ELSE IF (ACT > 0.5 .AND. ACT < 1.5) THEN
   ACT = 2.0
   INI = TIEMPO
END IF""",
    "TP": """IF (RESET > 0.5) THEN
   ACT = 0.0
ELSE IF (ACT > 0.5) THEN
   IF (SET <= 0.5 .AND. TIEMPO - INI >= PT - 0.5*DT) ACT = 0.0
ELSE IF (SET > 0.5 .AND. ANT < 0.5) THEN
   ACT = 1.0
   INI = TIEMPO
END IF
ANT = MERGE(1.0, 0.0, SET > 0.5)""",
    "TONR": """IF (RESET > 0.5) THEN
   ACT = 0.0
   ACU = 0.0
ELSE IF (SET > 0.5) THEN
   IF (ACT < 0.5) INI = TIEMPO
   ACT = 1.0
ELSE IF (ACT > 0.5) THEN
   ACU = MIN(ACU + TIEMPO - INI, PT)
   ACT = 0.0
END IF""",
    "PULSO": """IF (RESET > 0.5) THEN
   ACT = 0.0
ELSE IF (SET > 0.5 .AND. ACT < 0.5) THEN
   ACT = 1.0
   INI = TIEMPO
END IF"""}
# lo que se sabe de SET sin mirarlo
_RECUERDA = {"TON": "ACT > 0.5", "TOF": "ACT > 0.5 .AND. ACT < 1.5", "TP": ".FALSE.", "TONR": "ACT > 0.5", "PULSO": ".FALSE."}


def como_fortran(c, memorias, lentas=()):
    """El componente visto como uno de Fortran del usuario. lentas: entradas que actúan sólo sobre las memorias."""
    t = c.params["TIPO"]
    calculo = "\n".join([
        "LOGICAL :: S, R", "REAL :: E, FIN",
        "S = " + (_RECUERDA[t] if "SET" in lentas else "SET > 0.5"), "R = " + (".FALSE." if "RESET" in lentas else "RESET > 0.5"),
        "FIN = PT - 0.5*DT", "E = 0.0", "IF (ACT > 0.5) E = TIEMPO - INI", _CALCULO[t], "ET = MERGE(PT, MAX(E, 0.0), E >= FIN .AND. E > 0.0)"])
    inicio = "\n".join("%s = 0.0" % m for m in memorias)
    if t == "TOF" and "SET" not in lentas:                 # con SET desde antes, arranca con la salida puesta
        inicio += "\nIF (SET > 0.5) ACT = 1.0"
    return SimpleNamespace(id=c.id, params=dict(ENTRADAS="SET, RESET", SALIDAS="Q, ET", MEMORIAS=", ".join(memorias), DONDE="AUTO", CALCULO=calculo,
                                                INICIO=inicio, PASO=_PASO[t], INVERSA="", SUBPROGRAMAS=""))
