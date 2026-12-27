"""Bloque que manda un mensaje al registro de PSSE cuando se activa. El texto lleva los valores entre llaves: {I}, {I:.1}."""
import re
from types import SimpleNamespace

from ..nucleo.expresiones import CAMPO, ErrorExpresion

MEMORIAS = ("ANT",)
_CUANDO = {"SUBE": "ACTIVA > 0.5 .AND. ANT < 0.5", "CAMBIA": "(ACTIVA > 0.5) .NEQV. (ANT > 0.5)", "MIENTRAS": "ACTIVA > 0.5"}


def texto(formato, clase):
    """Expresión de Fortran con el mensaje armado. clase(NOMBRE) -> CON (real), ICON (entero) o TEXTO."""
    r, i = [], 0

    def fijo(t):
        if re.search("[{}]", t):
            raise ErrorExpresion("no se entiende «%s»: los valores van como {NOMBRE} o {NOMBRE:.2}" % t.strip())
        r.extend("'%s'" % t[k:k + 60].replace("'", "''") for k in range(0, len(t), 60))
    for m in re.finditer(CAMPO, formato):
        fijo(formato[i:m.start()])
        i, n, d = m.end(), m.group(1).upper(), m.group(2)
        c = clase(n)
        if c == "TEXTO" and d:
            raise ErrorExpresion("«%s» es un texto: no lleva decimales" % n)
        r.append("TRIM(%s)" % n if c == "TEXTO" else "TXT_ENTERO(%s)" % n if c == "ICON" and not d
                 else "TXT_REAL(%s, %s)" % ("REAL(%s)" % n if c == "ICON" else n, d or "-1"))
    fijo(formato[i:])
    if not r:
        raise ErrorExpresion("el mensaje está vacío")
    return " // ".join(r)


def como_fortran(c, expresion):
    return SimpleNamespace(id=c.id, mapa=getattr(c, "mapa", None), params=dict(
        ENTRADAS="ACTIVA, " + c.params["ENTRADAS"], SALIDAS="", MEMORIAS="ANT", DONDE="AUTO", CALCULO="", INICIO="ANT = 0.0", INVERSA="", SUBPROGRAMAS="",
        PASO="IF (%s) CALL AVISA(%s)\nANT = MERGE(1.0, 0.0, ACTIVA > 0.5)" % (_CUANDO[c.params["CUANDO"]], expresion)))


RUTINAS = """
   FUNCTION TXT_ENTERO(N) RESULT(T)
      INTEGER, INTENT(IN) :: N
      CHARACTER(LEN=:), ALLOCATABLE :: T
      CHARACTER(LEN=20) :: A
      WRITE(A, '(I0)') N
      T = TRIM(A)
   END FUNCTION TXT_ENTERO

   FUNCTION TXT_REAL(X, DECIMALES) RESULT(T)
      ! con DECIMALES < 0 van hasta cuatro, sin ceros al final
      REAL, INTENT(IN) :: X
      INTEGER, INTENT(IN) :: DECIMALES
      CHARACTER(LEN=:), ALLOCATABLE :: T
      CHARACTER(LEN=60) :: A
      CHARACTER(LEN=12) :: F
      INTEGER :: U
      IF (DECIMALES < 0 .AND. X /= 0.0 .AND. (ABS(X) < 1.0E-3 .OR. ABS(X) >= 1.0E6)) THEN
         WRITE(A, '(ES16.4)') X
      ELSE
         WRITE(F, '(A,I0,A)') '(F60.', MERGE(4, DECIMALES, DECIMALES < 0), ')'
         WRITE(A, F) X
         U = LEN_TRIM(A)
         DO WHILE (DECIMALES < 0 .AND. A(U:U) == '0')
            A(U:U) = ' '
            U = U - 1
         END DO
         IF (A(U:U) == '.') A(U:U) = ' '
      END IF
      T = TRIM(ADJUSTL(A))
   END FUNCTION TXT_REAL
"""
