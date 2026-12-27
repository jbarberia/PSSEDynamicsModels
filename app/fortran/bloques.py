"""Fortran de cada bloque, para calcular (MODE 2 y 3) y para inicializar (MODE 1).
Los nombres y el orden de los argumentos son los de ELEMBLOCKS (manual PAGV2, capítulo 24)."""
from ..nucleo.expresiones import como_factor as F

ARGUMENTOS = {"INTEGRADOR": ("T",), "RETARDO": ("K", "T"), "ADELANTO": ("K", "T1", "T2"), "WASHOUT": ("K", "T"),
              "PI": ("KP", "KI"), "PID": ("KP", "KI", "KD", "TD")}
INTEGRAN = ("INTEGRADOR", "PI", "PID")


def acotar(x, p):
    return "MAX(%s, MIN(%s, %s))" % (p["VMIN"], p["VMAX"], x)


def funcion(c, p, modo, senal, ks):
    nombre = ("NW" if c.limitado else "") + c.bloque.funcion + "_MODE%d" % modo
    args = [p[a] for a in ARGUMENTOS[c.tipo]]
    if c.tipo == "INTEGRADOR":           # con T <= 2 DELT las funciones de PSSE dejan pasar la entrada sin integrar: se usa T = 1
        args = ["1.0"]
        if modo > 1:
            senal = "%s / %s" % (F(senal), F(p["T"]))
    if c.limitado:
        args += [p["VMAX"], p["VMIN"]]
    args += [senal] + ks + (["IERR"] if modo == 1 else [])
    return "%s(%s)" % (nombre, ", ".join(args))


FORMAS = {"CUADRATICA": 1, "EXPONENCIAL": 2, "POTENCIA": 3}
CON_DATOS = ("SATURACION", "TABLA")          # usan las funciones de AUXILIARES y se controlan en MODE 1


def vector(xs):
    return "(/%s/)" % ", ".join(xs)


def _curva(c, p):
    if c.tipo == "TABLA":
        return ", ".join([vector(p["PUNTOS"][0]), vector(p["PUNTOS"][1]), ".%s." % str(c.params["FUERA"] == "EXTRAPOLA").upper()])
    return ", ".join([str(FORMAS[c.params["FORMA"]])] + [p[n] for n in ("E1", "SE1", "E2", "SE2")])


def control(c, p):
    """Devuelve en IERR si los datos de la curva sirven."""
    if c.tipo == "TABLA":
        return "IERR = CONTROL_TABLA(%s)" % vector(p["PUNTOS"][0])
    return "IERR = CONTROL_SATURA(%s)" % _curva(c, p)


def signos(c):
    return c.params["SIGNOS"]


def _suma(terminos):
    t = "".join((" + " if s == "+" else " - ") + v for s, v in terminos)
    return t[3:] if t.startswith(" + ") else "-" + t[3:]


def directo(c, p, e):
    """Salida de un bloque sin estados a partir de sus entradas."""
    t = c.tipo
    if t == "GANANCIA":
        return "%s * %s" % (F(p["K"]), e[0])
    if t == "SUMADOR":
        return _suma(zip(signos(c), e))
    if t == "A_ENTERO":
        return "%s(%s)" % ({"REDONDEA": "NINT", "TRUNCA": "INT", "ABAJO": "FLOOR", "ARRIBA": "CEILING"}[c.params["MODO"]], e[0])
    if t == "A_REAL":
        return e[0]
    if t == "PRODUCTO":
        return "%s * %s" % (e[0], e[1])
    if t == "COCIENTE":
        return "%s / %s" % (e[0], e[1])
    if t == "LIMITADOR":
        return acotar(e[0], p)
    if t in ("MAXIMO", "MINIMO"):
        return "%s(%s)" % (t[:3], ", ".join(e))
    if t == "BANDA":
        return "MAX(%s - %s, 0.0) + MIN(%s - %s, 0.0)" % (e[0], F(p["ALTO"]), e[0], F(p["BAJO"]))
    if t == "TABLA":
        return "TABLA(%s, %s)" % (e[0], _curva(c, p))
    if t == "SATURACION":
        return ("%s * " % e[0] if c.params["SALE"] == "E*SE" else "") + "SATURA(%s, %s)" % (e[0], _curva(c, p))
    if t == "SELECTOR":
        return "MERGE(%s, %s, %s == 0)" % (e[0], e[1], p["ICON"])
    raise KeyError(t)


def inverso(c, p, e, n, sal):
    """Entrada n (la única desconocida) que hace que la salida valga `sal`."""
    t = c.tipo
    if t == "GANANCIA":
        return "%s / %s" % (sal, F(p["K"]))
    if t == "SUMADOR":
        s = signos(c)
        if s[n] == "+":
            return _suma([("+", sal)] + [("-" if x == "+" else "+", v) for i, (x, v) in enumerate(zip(s, e)) if i != n])
        otros = [(x, v) for i, (x, v) in enumerate(zip(s, e)) if i != n]
        return _suma(sorted(otros + [("-", sal)], key=lambda q: q[0] != "+"))
    if t == "A_ENTERO":
        return "REAL(%s)" % sal
    if t == "A_REAL":
        return sal
    if t == "PRODUCTO":
        return "%s / %s" % (sal, e[1 - n])
    if t == "COCIENTE":
        return "%s * %s" % (sal, e[1]) if n == 0 else "%s / %s" % (e[0], sal)
    if t in ("LIMITADOR", "MAXIMO", "MINIMO", "SELECTOR"):
        return sal
    if t == "TABLA":
        return "INV_TABLA(%s, %s)" % (sal, _curva(c, p))
    if t == "SATURACION":
        return "INV_SATURA(%s, .%s., %s)" % (sal, str(c.params["SALE"] == "E*SE").upper(), _curva(c, p))
    if t == "BANDA":
        return "%s + MERGE(%s, MERGE(%s, 0.0, %s < 0.0), %s > 0.0)" % (sal, p["ALTO"], p["BAJO"], sal, sal)
    raise KeyError(t)


AUXILIARES = {"SATURACION": """
   INTEGER FUNCTION CONTROL_SATURA(FORMA, E1, S1, E2, S2)
      ! sin saturacion si los dos SE son cero; si no, E*SE tiene que crecer entre los dos puntos
      INTEGER, INTENT(IN) :: FORMA
      REAL, INTENT(IN) :: E1, S1, E2, S2
      CONTROL_SATURA = 0
      IF (S1 == 0.0 .AND. S2 == 0.0) RETURN
      IF (E1 <= 0.0 .OR. E2 <= E1 .OR. S1 < 0.0 .OR. E2*S2 <= E1*S1) CONTROL_SATURA = 4
      IF (FORMA > 1 .AND. S1 <= 0.0) CONTROL_SATURA = 4
   END FUNCTION CONTROL_SATURA

   REAL FUNCTION SATURA(E, FORMA, E1, S1, E2, S2)
      ! SE(E) por los puntos (E1,S1) y (E2,S2)
      INTEGER, INTENT(IN) :: FORMA
      REAL, INTENT(IN) :: E, E1, S1, E2, S2
      REAL :: A, R
      SATURA = 0.0
      IF (S1 == 0.0 .AND. S2 == 0.0) RETURN
      IF (CONTROL_SATURA(FORMA, E1, S1, E2, S2) /= 0) RETURN
      SELECT CASE (FORMA)
      CASE (1)      ! B*(E - A)**2/E
         R = SQRT(E1*S1/(E2*S2))
         A = (E1 - R*E2)/(1.0 - R)
         IF (E > MAX(A, 0.0)) SATURA = E2*S2*((E - A)/(E2 - A))**2/E
      CASE (2)      ! A*EXP(B*E)
         SATURA = S1*EXP(LOG(S2/S1)*(E - E1)/(E2 - E1))
      CASE (3)      ! A*E**B
         IF (E > 0.0) SATURA = S1*(E/E1)**(LOG(S2/S1)/LOG(E2/E1))
      END SELECT
   END FUNCTION SATURA

   REAL FUNCTION INV_SATURA(Y, PRODUCTO, FORMA, E1, S1, E2, S2)
      ! E que da Y = E*SE(E) o Y = SE(E), por biseccion. IERR = 5 si no existe
      REAL, INTENT(IN) :: Y, E1, S1, E2, S2
      LOGICAL, INTENT(IN) :: PRODUCTO
      INTEGER, INTENT(IN) :: FORMA
      REAL :: A, B, F
      INTEGER :: I
      A = 0.0
      B = 10.0*E2
      DO I = 1, 60
         INV_SATURA = 0.5*(A + B)
         F = SATURA(INV_SATURA, FORMA, E1, S1, E2, S2)
         IF (PRODUCTO) F = F*INV_SATURA
         IF (F < Y) THEN
            A = INV_SATURA
         ELSE
            B = INV_SATURA
         END IF
      END DO
      IERR = 0
      IF (ABS(F - Y) > 1.0E-4*MAX(1.0, ABS(Y))) IERR = 5
   END FUNCTION INV_SATURA
""", "TABLA": """
   INTEGER FUNCTION CONTROL_TABLA(X)
      REAL, INTENT(IN) :: X(:)
      CONTROL_TABLA = 0
      IF (ANY(X(2:) <= X(:SIZE(X) - 1))) CONTROL_TABLA = 4
   END FUNCTION CONTROL_TABLA

   REAL FUNCTION TABLA(U, X, Y, EXTRAPOLA)
      ! interpolacion lineal; afuera sigue el ultimo tramo o mantiene el valor del extremo
      REAL, INTENT(IN) :: U, X(:), Y(:)
      LOGICAL, INTENT(IN) :: EXTRAPOLA
      REAL :: V
      INTEGER :: I, NP
      NP = SIZE(X)
      V = U
      IF (.NOT. EXTRAPOLA) V = MAX(X(1), MIN(X(NP), U))
      I = 1
      DO WHILE (I < NP - 1)
         IF (V <= X(I+1)) EXIT
         I = I + 1
      END DO
      TABLA = Y(I)
      IF (X(I+1) > X(I)) TABLA = Y(I) + (Y(I+1) - Y(I))*(V - X(I))/(X(I+1) - X(I))
   END FUNCTION TABLA

   REAL FUNCTION INV_TABLA(U, X, Y, EXTRAPOLA)
      ! X del primer tramo que da U. IERR = 5 si no existe
      REAL, INTENT(IN) :: U, X(:), Y(:)
      LOGICAL, INTENT(IN) :: EXTRAPOLA
      REAL :: R, TOL
      INTEGER :: I, NP
      NP = SIZE(X)
      IERR = 0
      INV_TABLA = X(1)
      TOL = 1.0E-6*MAX(1.0, ABS(U))
      DO I = 1, NP - 1
         IF (Y(I+1) == Y(I)) THEN
            INV_TABLA = X(I)
            IF (ABS(U - Y(I)) <= TOL) RETURN
            CYCLE
         END IF
         R = (U - Y(I))/(Y(I+1) - Y(I))
         INV_TABLA = X(I) + R*(X(I+1) - X(I))
         IF (MIN(Y(I), Y(I+1)) - TOL <= U .AND. U <= MAX(Y(I), Y(I+1)) + TOL) RETURN
         IF (EXTRAPOLA .AND. ((I == 1 .AND. R < 0.0) .OR. (I == NP - 1 .AND. R > 1.0))) RETURN
      END DO
      INV_TABLA = X(1)
      IF (ABS(U - Y(NP)) < ABS(U - Y(1))) INV_TABLA = X(NP)
      IERR = 5
   END FUNCTION INV_TABLA
"""}
