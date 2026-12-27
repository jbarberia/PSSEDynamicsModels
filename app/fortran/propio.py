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
from ..nucleo.expresiones import ErrorExpresion, identificadores, traducir

PARTES = (("INICIO", 1), ("CALCULO", 2), ("PASO", 3), ("INVERSA", 4))
DADOS = ("TIEMPO", "DT", "BARRA", "MAQUINA")
RESERVADOS = {"J", "L", "M", "MC", "LD", "KM", "RS", "IDVX", "IDVT", "ISGX", "IDC", "IDX", "IMC", "MINS", "ACCION", "CON", "ICON", "VAR", "STATE", "TIME", "DELT", "REAL"} | set(DADOS)
MANIOBRAS = {"DIST_MACHINE_TRIP": ("DISPARA_MAQUINA", 2), "DIST_BRANCH_TRIP": ("ABRE_RAMA", 3), "DIST_BUS_TRIP": ("DESCONECTA_BARRA", 1)}
RUTINAS = {n for n, _ in MANIOBRAS.values()}


def traducir_bat(linea):
    """Un comando BAT_... de un .idv, o su línea psspy... de un .py, pasa a la rutina que actúa desde adentro de un modelo."""
    m = re.match(r"(?P<antes>[^'!]*?)(?:\bCALL\s+)?\b(?:BAT_|PSSPY\.)(?P<f>\w+?)(?:API)?\s*(?=[,(])(?P<r>.*)\Z", linea, re.I)
    if not m:
        return linea
    f, r = m.group("f").upper(), m.group("r").strip().rstrip("$;").strip()
    if f not in MANIOBRAS:
        raise ErrorExpresion("%s no se puede ejecutar desde un modelo; se admiten %s" % (
            m.group("f"), ", ".join("BAT_" + x for x in MANIOBRAS)))
    r = r[1:-1] if r.startswith("(") and r.endswith(")") else r.lstrip(",")
    r = re.sub(r'r?"""(.*?)"""|"(.*?)"', lambda q: "'%s'" % (q.group(1) or q.group(2) or ""), r)
    args = [x.strip() for x in re.findall(r"(?:'[^']*'|[^,'])+", r) if x.strip()]
    nombre, n = MANIOBRAS[f]
    if len(args) != n:
        raise ErrorExpresion("%s lleva %d datos: «%s»" % (m.group("f"), n, linea.strip()))
    return "%sCALL %s(%s)" % (m.group("antes"), nombre, ", ".join(args))


def _ascii(t):
    return unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode()


class Propio:
    """Lee los parámetros de un componente FORTRAN y arma su texto. Junta los problemas en `errores`."""

    def __init__(self, c, planilla, rele=False):
        """planilla(NOMBRE) -> (clase, texto que lo lee) o None"""
        q = c.params
        self.id, self.errores = c.id, []
        self.ent, self.sal, self.mem = (lista(q[n]) for n in ("ENTRADAS", "SALIDAS", "MEMORIAS"))
        self.codigo = {}
        propios = self.ent + self.sal + self.mem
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
            if re.match(r"DIST_\w+API\Z|BAT_", n):
                self.errores.append("%s no funciona llamada desde un modelo: usar %s, en «Una vez por paso»" % (n, ", ".join(sorted(RUTINAS))))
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

    def subrutina(self, d, lugar, quien, largo=2):
        """d: dialecto; lugar[memoria] -> texto del índice de su VAR; quien: número e identificador del equipo"""
        s = ["SUBROUTINE BLQ_%s(%s)" % (self.id, ", ".join(["ACCION"] + self.ent + self.sal)), "   IMPLICIT NONE",
             "   INTEGER, INTENT(IN) :: ACCION"]
        s += ["   REAL, INTENT(INOUT) :: %s" % n for n in self.ent + self.sal]
        s += ["   REAL :: %s" % n for n in self.mem]
        s += ["   %s :: %s" % ("INTEGER" if c == "ICON" else "REAL", n) for n, c, _ in self.datos]
        s += ["   REAL :: TIEMPO, DT", "   INTEGER :: BARRA", "   CHARACTER(LEN=%d) :: MAQUINA" % largo,
              "   TIEMPO = " + d.escalar("TIME"), "   DT = " + d.escalar("DELT"), "   BARRA = " + quien[0],
              "   MAQUINA = " + quien[1]]
        s += ["   %s = %s" % (n, t) for n, _, t in self.datos]
        s += ["   %s = %s" % (n, d.lee("VAR", lugar[n])) for n in self.mem]
        s.append("   SELECT CASE (ACCION)")
        for p, k in PARTES:
            if p in self.tiene:
                s += ["   CASE (%d)      ! %s" % (k, p.lower()), "      BLOCK"]
                s += [("         " + x) if x.strip() else "" for x in self.codigo[p].splitlines()] + ["      END BLOCK"]
        s.append("   END SELECT")
        if self.mem:
            s.append("   IF (ACCION == 1 .OR. ACCION == 3) THEN")
            s += ["      " + d.pone("VAR", lugar[n], n) for n in self.mem]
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
      CHARACTER(LEN=*), INTENT(IN) :: TEXTO
      WRITE(DBUF01, '(A,I7,1X,A,A,F9.4,2A)') ' %s en ', %s, TRIM(%s), ' t =', %s, ': ', TEXTO
      CALL REPORTS(%s, DBUF01, 1)
   END SUBROUTINE AVISA
""" % (modelo, quien[0], quien[1], d.escalar("TIME"), d.escalar("IPRT"))
    maq = """
   SUBROUTINE DISPARA_MAQUINA(NB, ID)
      ! no hace nada si la maquina ya esta fuera de servicio
""" + modulo % "GENTRP" + """      INTEGER, INTENT(IN) :: NB
      CHARACTER(LEN=*), INTENT(IN) :: ID
      CHARACTER(LEN=2) :: CK
      INTEGER :: ESTADO, IE
      EXTERNAL MACINT
      CK = ID
      ESTADO = 0
      CALL MACINT(NB, CK, 'STATUS', ESTADO, IE)
      IF (IE /= 0 .OR. ESTADO == 0) RETURN
""" + ensayo("disparo de maquina") + """      CALL GENTRP(NB, CK)
   END SUBROUTINE DISPARA_MAQUINA

   SUBROUTINE DESCONECTA_BARRA(NB)
""" + modulo % "BSDSCN1" + """      INTEGER, INTENT(IN) :: NB
      INTEGER :: IX
      EXTERNAL BSSQNC
      IX = 0
      CALL BSSQNC(NB, IX)
      IF (IX <= 0) RETURN
      IF (%s > 3) RETURN
""" % d.lee("JCODE", "IX") + ensayo("desconexion de barra") + """      CALL BSDSCN1(NB)
   END SUBROUTINE DESCONECTA_BARRA
"""
    if icon:
        i = icon
        maq += """
   SUBROUTINE ABRE_RAMA(DESDE, HASTA, ID)
      ! no hace nada si la rama ya esta abierta. LINTRP lee sus datos de tres ICON seguidos
""" + modulo % "LINTRP" + """      INTEGER, INTENT(IN) :: DESDE, HASTA
      CHARACTER(LEN=*), INTENT(IN) :: ID
      CHARACTER(LEN=2) :: CK
      INTEGER :: ESTADO, IE
      EXTERNAL BRNINT
      CK = ID
      ESTADO = 0
      CALL BRNINT(DESDE, HASTA, CK, 'STATUS', ESTADO, IE)
      IF (IE /= 0 .OR. ESTADO == 0) RETURN
""" + ensayo("apertura de rama") + "      %s\n      %s\n      %s\n" % (
            d.pone("ICON", i(0), "DESDE"), d.pone("ICON", i(1), "HASTA"), d.pone("CHRICN", i(2), "CK")) + """      CALL LINTRP(%s)
   END SUBROUTINE ABRE_RAMA
""" % i(0)
    return r, maq
