"""Bloque con Fortran del usuario: cada uno se vuelve una subrutina interna del modelo.

Se escribe por partes. Inicio: MODE 1. Cálculo: da las salidas, en MODE 2 y 3. Una vez por paso: guarda memorias y puede maniobrar.
Inversa: en MODE 1, da las entradas a partir de las salidas.

Dónde corre «una vez por paso» (medido en PSSE 34 y 36 contra la maniobra hecha desde afuera):
  MODE 2    con la red resuelta, antes de integrar. Las maniobras no actúan.
  MODE 3    al calcular las salidas, antes de resolver la red. Las maniobras actúan. PSSE no admite otra cosa en los controles de máquina.
  T-ENTRY   apenas resuelta la red (IT=2). Es el lugar de las protecciones y de los «otros». Las maniobras actúan."""
import re
import unicodedata

from ..catalogo import lista
from ..nucleo.documento import NOMBRE
from ..nucleo.expresiones import LARGO_TEXTO, ErrorExpresion, identificadores, traducir

PARTES = (("INICIO", 1), ("CALCULO", 2), ("PASO", 3), ("INVERSA", 4))
DADOS = ("TIEMPO", "DT", "BARRA", "MAQUINA")
RESERVADOS = {"J", "L", "M", "MC", "LD", "KM", "RS", "IDVX", "IDVT", "ISGX", "IDC", "IDX", "IMC", "MINS", "ACCION", "CON", "ICON", "VAR", "STATE", "TIME", "DELT", "REAL"} | set(DADOS)
MANIOBRAS = {"DIST_MACHINE_TRIP": ("DISPARA_MAQUINA", 2), "DIST_BRANCH_TRIP": ("ABRE_RAMA", 3), "DIST_BUS_TRIP": ("DESCONECTA_BARRA", 1)}
RUTINAS = {n for n, _ in MANIOBRAS.values()}
# rutinas de PSSE que piden tantas barras (enteros) y después un identificador (texto). PSSE no revisa los tipos: con otro da basura
CON_ID = dict([(n, 1) for n in "LODDT1 LODDT2 LODINT LODNAME LODTYPE MACCHR MACDAT MACDT2 MACIND MACINT MACSTT INDDT1 INDDT2 INDINT FXSDT1 FXSDT2 FXSINT".split()]
              + [(n, 2) for n in "BRNCUR BRNDAT BRNDT2 BRNFLO BRNINT BRNMSC BRNMVA BRNNAM BRNSTT TRNDAT XFRDAT XFRINT XFRNAM".split()]
              + [(n, 3) for n in "TR3DAT TR3DT2 TR3INT TR3NAM WNDDAT WNDDT2 WNDINT".split()]
              + [("DISPARA_MAQUINA", 1), ("ABRE_RAMA", 2), ("DIST_3WIND_TRIPAPI", 3)])


def traducir_bat(linea):
    """Un comando BAT_... de un .idv, su línea psspy... de un .py o la llamada a DIST_..._TRIPAPI pasan a la rutina que actúa desde
    adentro de un modelo. El código de error, si se pide, tiene los mismos valores que el de PSSE."""
    n = len(re.match(r"(?:'[^']*'|\"[^\"]*\"|[^'\"!])*", linea).group(0))
    linea, nota = (linea[:n].rstrip(), linea[len(linea[:n].rstrip()):]) if linea[n:n + 1] == "!" else (linea, "")
    m = re.match(r"(?P<antes>[^'!]*?)(?:\bCALL\s+)?\b(?:BAT_|PSSPY\.)(?P<f>\w+?)(?:API)?\s*(?=[,(])(?P<r>.*)\Z", linea, re.I)
    d = None if m else re.match(r"(?P<antes>[^'!]*?)(?:\bCALL\s+|\b(?P<x>[A-Z]\w*)\s*=\s*)(?P<f>DIST_(?:MACHINE|BRANCH|BUS)_TRIP)API\s*(?P<r>\(.*\))\s*\Z", linea, re.I)
    if not (m or d):
        return linea + nota
    m = m or d
    f, r = m.group("f").upper(), m.group("r").strip().rstrip("$;").strip()
    if f not in MANIOBRAS:
        raise ErrorExpresion("%s no se puede ejecutar desde un modelo; se admiten %s" % (
            m.group("f"), ", ".join("BAT_" + x for x in MANIOBRAS)))
    r = r[1:-1] if r.startswith("(") and r.endswith(")") else r.lstrip(",")
    r = re.sub(r'r?"""(.*?)"""|"(.*?)"', lambda q: "'%s'" % (q.group(1) or q.group(2) or ""), r)
    args = [x.strip() for x in re.findall(r"(?:'[^']*'|[^,'])+", r) if x.strip()]
    nombre, n = MANIOBRAS[f]
    if d and d.group("x"):
        args.append(d.group("x"))
    if len(args) != n and not (d and len(args) == n + 1):
        raise ErrorExpresion("%s lleva %d datos%s: «%s»" % (m.group("f"), n, " y el código de error" if d else "", linea.strip()))
    return "%sCALL %s(%s)%s" % (m.group("antes"), nombre, ", ".join(args), nota)


def _ascii(t):
    return unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode()


class Propio:
    """Lee los parámetros de un componente FORTRAN y arma su texto. Junta los problemas en `errores`."""

    def __init__(self, c, planilla, rele=False):
        """planilla(NOMBRE) -> (clase, texto que lo lee) o None"""
        q = c.params
        self.id, self.errores, self.avisos = c.id, [], []
        self.tipo = {}           # entrada o salida -> ICON o TEXTO, si le llega directo un ICON, o ENTERO; las demás son REAL
        self.ent, self.sal, self.mem = (lista(q[n]) for n in ("ENTRADAS", "SALIDAS", "MEMORIAS"))
        self.codigo = {}
        propios = self.ent + self.sal + self.mem
        self.enteros = lista(q.get("ENTEROS", ""))
        for n in self.enteros:
            if n not in propios:
                self.errores.append("«%s» está entre los enteros y no es una entrada, salida ni memoria" % n)
            elif n in self.tipo or n not in self.mem:
                self.tipo[n] = "ENTERO"
        for n in propios:
            if not NOMBRE.match(n) or len(n) > 20:
                self.errores.append("nombre no válido «%s»" % n)
            elif n in RESERVADOS:
                self.errores.append("«%s» es un nombre reservado" % n)
        if len(set(propios)) != len(propios):
            self.errores.append("hay nombres repetidos entre entradas, salidas y memorias")
        if len(self.ent) > 20 or len(self.sal) > 20:
            self.errores.append("hasta 20 entradas y 20 salidas")
        q = {n: _ascii(v) for n, v in q.items()}
        for parte, _ in PARTES:
            try:
                self.codigo[parte] = "\n".join(traducir_bat(x.rstrip()) for x in q[parte].strip("\n").splitlines())
            except ErrorExpresion as e:
                self.errores.append(str(e))
                self.codigo[parte] = ""
        self.codigo["SUBPROGRAMAS"] = q["SUBPROGRAMAS"].strip("\n")
        self.usa = {p: identificadores(t) for p, t in self.codigo.items()}
        todo = set().union(*self.usa.values())
        for n in sorted(todo):
            if re.match(r"DIST_\w+API\Z", n):
                self.avisos.append("%s: PSSE puede no ejecutarla desde adentro de un modelo. Revisar el código de error que devuelve" % n)
            elif n.startswith("BAT_"):
                self.errores.append("%s no se entiende: escribirlo entero en una sola línea" % n)
        for p in ("INICIO", "CALCULO", "INVERSA"):
            if self.usa[p] & RUTINAS:
                self.errores.append("las maniobras van sólo en «Una vez por paso»")
        self.maniobra = bool(todo & RUTINAS)
        self.rama = "ABRE_RAMA" in todo
        self.donde = q["DONDE"] if q["DONDE"] != "AUTO" else "TENTRY" if rele else "MODE3"
        if self.codigo["PASO"].strip():
            if self.donde == "TENTRY" and not rele:
                self.errores.append("PSSE admite el T-ENTRY sólo en las clases de protección, dispositivo de rama y otros")
            elif self.donde == "MODE3" and rele:
                self.errores.append("un relé corre en el T-ENTRY o en MODE 2")
            if self.donde == "MODE2" and self.maniobra:
                self.errores.append("en MODE 2 las maniobras no actúan: usar %s" % ("T-ENTRY" if rele else "MODE 3"))
        for n in self.sal:
            if n not in self.usa["CALCULO"]:
                self.errores.append("el cálculo no da la salida %s" % n)
        self.tiene = {p for p, _ in PARTES if self.codigo[p].strip()}
        self.datos = []                                    # (nombre, clase, texto) de la planilla que usa el código
        for n in sorted(set().union(*(self.usa[p] for p, _ in PARTES)) - set(propios)):
            x = planilla(n)
            if x and n in RESERVADOS:
                self.errores.append("el dato «%s» tiene un nombre reservado" % n)
            elif x:
                self.datos.append((n,) + x)
        for n in propios:
            if planilla(n):
                self.errores.append("«%s» también es un dato de la planilla: cambiar uno de los dos" % n)

    def llamada(self, accion, ent, sal):
        return "CALL BLQ_%s(%s)" % (self.id, ", ".join([str(accion)] + ent + sal))

    def _clases(self):
        """CON (real), ICON (entero) o TEXTO de cada nombre que usa el código."""
        r = {n: {"ENTERO": "ICON", "ENTRA": "CON", "REAL": "CON"}.get(self.tipo.get(n), self.tipo.get(n, "CON")) for n in self.ent + self.sal}
        r.update({n: "ICON" if n in self.enteros else "CON" for n in self.mem}, **{n: c for n, c, _ in self.datos})
        return r

    def llamadas(self):
        """Problemas de tipo en las llamadas a PSSE: un ICON entero como identificador, una señal como número de barra."""
        tipo = dict(self._clases(), TIEMPO="CON", DT="CON")
        r = []
        for p, _ in PARTES:
            for x in self.codigo[p].splitlines():
                x = re.match(r"(?:'[^']*'|\"[^\"]*\"|[^'\"!])*", x).group(0)
                for f, a in re.findall(r"\b([A-Z]\w*)\s*\(((?:'[^']*'|\"[^\"]*\"|[^'\"()])*)\)", x, re.I):
                    if f.upper() not in CON_ID:
                        continue
                    n = CON_ID[f.upper()]
                    a = [q.strip().upper() for q in re.findall(r"(?:'[^']*'|\"[^\"]*\"|[^,'\"])+", a)]
                    for q in a[:n]:
                        if tipo.get(q, "ICON") != "ICON" or q[:1] in "'\"" or re.match(r"\d*\.\d*\Z", q):
                            r.append("en %s, %s es un número de barra y tiene que ser entero: ponerlo en un ICON o pasarlo por «Real a entero»" % (f, q))
                    for q in a[n:n + 1]:
                        if tipo.get(q, "TEXTO") != "TEXTO" or re.match(r"[\d.]+\Z", q):
                            r.append("en %s, %s es un identificador y tiene que ser texto: escribir el valor del ICON entre comillas, por ejemplo '1'" % (f, q))
        return list(dict.fromkeys(r))

    def _logicas(self, texto):
        """IF (X) con X numérico, que Fortran no admite, pasa a IF (X /= 0)."""
        numeros = self._clases()

        def cambia(m):
            c = numeros.get(m.group(3).upper(), "TEXTO") if m.group(3) else "TEXTO"
            return m.group(0) if c == "TEXTO" else "%s(%s %s %s)" % (m.group(1), m.group(3), "==" if m.group(2) else "/=", "0" if c == "ICON" else "0.0")
        return re.sub(r"'[^'\n]*'|\"[^\"\n]*\"|![^\n]*|(\b(?:IF|WHILE)\s*)\(\s*(\.NOT\.\s*)?([A-Z]\w*)\s*\)", cambia, texto, flags=re.I)

    def subrutina(self, d, lugar, quien, largo=2):
        """d: dialecto; lugar[memoria] -> texto del índice de su VAR; quien: número e identificador del equipo"""
        s = ["SUBROUTINE BLQ_%s(%s)" % (self.id, ", ".join(["ACCION"] + self.ent + self.sal)), "   IMPLICIT NONE",
             "   INTEGER, INTENT(IN) :: ACCION"]
        s += ["   %s :: %s" % ({"ICON": "INTEGER, INTENT(IN)", "TEXTO": "CHARACTER(LEN=*), INTENT(IN)", "ENTRA": "REAL, INTENT(IN)",
                               "ENTERO": "INTEGER, INTENT(INOUT)"}.get(self.tipo.get(n), "REAL, INTENT(INOUT)"), n)
              for n in self.ent + self.sal]
        s += ["   %s :: %s" % ("INTEGER" if n in self.enteros else "REAL", n) for n in self.mem]
        s += ["   %s :: %s" % ({"ICON": "INTEGER", "TEXTO": "CHARACTER(LEN=%d)" % LARGO_TEXTO}.get(c, "REAL"), n) for n, c, _ in self.datos]
        if any("IERR" in self.usa[p] for p, _ in PARTES) and "IERR" not in self.ent + self.sal + self.mem + [n for n, _, _ in self.datos]:
            s.append("   INTEGER :: IERR")
        s += ["   REAL :: TIEMPO, DT", "   INTEGER :: BARRA", "   CHARACTER(LEN=%d) :: MAQUINA" % largo,
              "   TIEMPO = " + d.escalar("TIME"), "   DT = " + d.escalar("DELT"), "   BARRA = " + quien[0],
              "   MAQUINA = " + quien[1]]
        s += ["   %s = %s" % (n, t) for n, _, t in self.datos]
        s += ["   %s = %s" % (n, ("NINT(%s)" if n in self.enteros else "%s") % d.lee("VAR", lugar[n])) for n in self.mem]
        s.append("   SELECT CASE (ACCION)")
        for p, k in PARTES:
            if p in self.tiene:
                s += ["   CASE (%d)      ! %s" % (k, p.lower()), "      BLOCK"]
                s += [("         " + x) if x.strip() else "" for x in self._logicas(self.codigo[p]).splitlines()] + ["      END BLOCK"]
        s.append("   END SELECT")
        if self.mem:
            s.append("   IF (ACCION == 1 .OR. ACCION == 3) THEN")
            s += ["      " + d.pone("VAR", lugar[n], "REAL(%s)" % n if n in self.enteros else n) for n in self.mem]
            s.append("   END IF")
        return s + ["END SUBROUTINE BLQ_%s" % self.id, ""]


def valor(mapa, n, acceso_planilla, traduce):
    """Dato que el código llama n: un CON o ICON del modelo o, adentro de un bloque, un parámetro."""
    if mapa is None:
        return acceso_planilla(n)
    if n not in mapa:
        return None
    x = acceso_planilla(mapa[n].strip().upper())
    return x or ("CON", traducir(mapa[n], traduce))


def rutinas(d, solo, icon, modelo, quien):
    """Avisos y maniobras para el código del usuario. `icon`: primer ICON de los tres que usa LINTRP."""
    modulo = "      USE MODSHR, ONLY: %s\n" if d.nuevo else "%.0s"
    ensayo = lambda t: "" if not solo else """      IF (%s /= 0) THEN
         CALL AVISA('en la red haria: %s')
         RETURN
      END IF
""" % (solo, t)
    r = """
   SUBROUTINE AVISA(TEXTO)
      ! un texto largo sigue en otros renglones: el de PSSE tiene 132 caracteres
      CHARACTER(LEN=*), INTENT(IN) :: TEXTO
      INTEGER :: DESDE, HASTA
      DESDE = 1
      DO
         HASTA = MIN(DESDE + 69, LEN_TRIM(TEXTO))
         IF (HASTA < LEN_TRIM(TEXTO) .AND. INDEX(TEXTO(DESDE:HASTA), ' ') > 1) HASTA = DESDE - 1 + INDEX(TEXTO(DESDE:HASTA), ' ', .TRUE.)
         IF (DESDE == 1) THEN
            WRITE(DBUF01, '(A,I7,1X,A,A,F9.4,2A)') ' %s en ', %s, TRIM(%s), ' t =', %s, ': ', TEXTO(DESDE:HASTA)
         ELSE
            WRITE(DBUF01, '(2A)') '      ', TEXTO(DESDE:HASTA)
         END IF
         CALL REPORTS(%s, DBUF01, 1)
         DESDE = HASTA + 1
         IF (DESDE > LEN_TRIM(TEXTO)) EXIT
      END DO
   END SUBROUTINE AVISA
""" % (modelo, quien[0], quien[1], d.escalar("TIME"), d.escalar("IPRT"))
    maq = """
   SUBROUTINE DISPARA_MAQUINA(NB, ID, CODIGO)
      ! no hace nada si la maquina ya esta fuera de servicio
""" + modulo % "GENTRP" + """      INTEGER, INTENT(IN) :: NB
      CHARACTER(LEN=*), INTENT(IN) :: ID
      INTEGER, INTENT(OUT), OPTIONAL :: CODIGO      ! 0 bien, 2 no esta la barra, 3 no esta la maquina, 4 ya estaba afuera
      CHARACTER(LEN=2) :: CK
      INTEGER :: ESTADO, IE
      EXTERNAL MACINT
      CK = ID
      ESTADO = 0
      CALL MACINT(NB, CK, 'STATUS', ESTADO, IE)
      IF (PRESENT(CODIGO)) CODIGO = MERGE(IE + 1, MERGE(4, 0, IE /= 0 .OR. ESTADO == 0), IE == 1 .OR. IE == 2)
      IF (IE /= 0 .OR. ESTADO == 0) RETURN
""" + ensayo("disparo de maquina") + """      CALL GENTRP(NB, CK)
   END SUBROUTINE DISPARA_MAQUINA

   SUBROUTINE DESCONECTA_BARRA(NB, CODIGO)
""" + modulo % "BSDSCN1" + """      INTEGER, INTENT(IN) :: NB
      INTEGER, INTENT(OUT), OPTIONAL :: CODIGO      ! 0 bien, 2 no esta la barra, 3 ya estaba desconectada
      INTEGER :: IX
      EXTERNAL BSSQNC
      IX = 0
      CALL BSSQNC(NB, IX)
      IF (PRESENT(CODIGO)) CODIGO = 2
      IF (IX <= 0) RETURN
      IF (PRESENT(CODIGO)) CODIGO = MERGE(3, 0, %s > 3)
      IF (%s > 3) RETURN
""" % ((d.lee("JCODE", "IX"),) * 2) + ensayo("desconexion de barra") + """      CALL BSDSCN1(NB)
   END SUBROUTINE DESCONECTA_BARRA
"""
    if icon:
        i = icon
        maq += """
   SUBROUTINE ABRE_RAMA(DESDE, HASTA, ID, CODIGO)
      ! no hace nada si la rama ya esta abierta. LINTRP lee sus datos de tres ICON seguidos
""" + modulo % "LINTRP" + """      INTEGER, INTENT(IN) :: DESDE, HASTA
      CHARACTER(LEN=*), INTENT(IN) :: ID
      INTEGER, INTENT(OUT), OPTIONAL :: CODIGO      ! 0 bien, 2 no esta la barra, 3 no esta la rama, 4 ya estaba abierta
      CHARACTER(LEN=2) :: CK
      INTEGER :: ESTADO, IE
      EXTERNAL BRNINT
      CK = ID
      ESTADO = 0
      CALL BRNINT(DESDE, HASTA, CK, 'STATUS', ESTADO, IE)
      IF (PRESENT(CODIGO)) CODIGO = MERGE(IE + 1, MERGE(4, 0, IE /= 0 .OR. ESTADO == 0), IE == 1 .OR. IE == 2)
      IF (IE /= 0 .OR. ESTADO == 0) RETURN
""" + ensayo("apertura de rama") + "      %s\n      %s\n      %s\n" % (
            d.pone("ICON", i(0), "DESDE"), d.pone("ICON", i(1), "HASTA"), d.pone("CHRICN", i(2), "CK")) + """      CALL LINTRP(%s)
   END SUBROUTINE ABRE_RAMA
""" % i(0)
    return r, maq
