"""Equipos a los que se conecta un modelo: argumentos de la subrutina, dónde están sus datos, cómo se sabe si está en servicio y su registro .dyr.

En las plantillas, {NOMBRE} es el arreglo de PSSE con el índice del equipo, {NOMBRE:IB} con otro índice y {#CAMPO} el ICON que guarda un dato de
identificación. PSSE no le pasa al modelo todos los datos de su equipo. En ramas y transformadores se leen del encabezado del .dyr, que queda en el
módulo DYNAMICS (`cabeza`, ver CABEZA); en relés de línea y máquinas de inducción van en ICON propios (`guarda`).
Medido en PSSE 34 y 36: CURNT sólo existe en el T-ENTRY; en MODE 1 el T-ENTRY se llama antes que el programa principal."""
from collections import OrderedDict, namedtuple

Campo = namedtuple("Campo", "titulo clase defecto")
CAMPOS = OrderedDict([
    ("BARRA", Campo("Barra", "barra", "1")),
    ("BARRA2", Campo("Barra del otro extremo", "barra", "2")),
    ("BARRA3", Campo("Tercera barra", "barra", "3")),
    ("ID", Campo("Identificador", "id", "1")),
    ("NOMBRE", Campo("Nombre del equipo", "nombre", "EQUIPO")),
    ("RS", Campo("Lugar del relé (1 o 2)", "de 1 a 2", "1")),
    ("TIPO", Campo("Equipo (1 cc de dos terminales, 2 multiterminal, 3 VSC, 4 FACTS)", "de 1 a 4", "1")),
    ("PUNTO", Campo("Punto de entrada de la señal", "de 1 a 12", "1")),
    ("INSTANCIA", Campo("Número de instancia", "barra", "1")),
    ("BARRA_LP", Campo("Barra de la unidad de baja presión", "barra", "1")),
    ("ID_LP", Campo("Identificador de la unidad de baja presión", "id", "2")),
])


# dónde deja PSSE los datos del encabezado. Medido en 34 y 36: números de barra externos, en el orden del .dyr, también al volver de un snapshot.
# El identificador ocupa 2 caracteres de los 12; el tercero es un nulo, que corta los mensajes
CABEZA = {"BARRA": "CCTBUS1", "BARRA2": "CCTBUS2", "BARRA3": "CCTBUS3", "ID": "CCTDVID"}


class Equipo:
    def __init__(self, titulo, var, indices, campos, registro, barra, fuera="", args=("ISLOT",), numero="NUMBUS(ABS(IB))", id="", lee=(),
                 guarda=(), enteros=(), previo=(), largo=2, cabeza=()):
        """indices: arreglo, o los cuatro accesos J K L M. barra, fuera y registro: texto, o {34: ..., 36: ...}.
        numero e id: con qué se nombra en los avisos. lee: campo -> expresión. enteros: variables locales que hacen falta."""
        self.titulo, self.var, self.indices, self.campos = titulo, var, indices, campos
        self._registro, self._barra, self._fuera = registro, barra, fuera
        self.args, self.numero, self._id = args, numero, id
        self.lee, self.guarda, self.enteros, self.previo, self.largo = dict(lee), guarda, enteros, previo, largo
        self.cabeza = cabeza

    @property
    def propios(self):
        """Datos que los bloques pueden usar con el nombre EQ_<campo>."""
        return self.guarda + self.cabeza

    @staticmethod
    def _v(x, version):
        return x[version] if isinstance(x, dict) else x

    def registro(self, version):
        return self._v(self._registro, version)

    def barra(self, version):
        x = self._v(self._barra, version)
        return (x,) if isinstance(x, str) else x

    def fuera(self, version):
        return self._v(self._fuera, version)

    def id(self, version):
        return self._v(self._id, version)

    @property
    def tiene_barra(self):
        return self._barra != "IB = 0"


_USR = "{BARRA} '%s' '{ID}' {M}"
_MAQ = dict(var="MC", id="{MACHID}")
_FUERA_MAQ = "IB == 0 .OR. {JCODE:MAX(IB, 1)} > 3 .OR. {MCSTAT} <= 0"
_CARGA = ("{LDSTRT:1, ISLOT}", "{LDSTR2:1, ISLOT2}", "{LDSTR2:2, ISLOT2}", "{LDSTRT:2, ISLOT}")
_IB_ICON = "CALL BSSQNC({#BARRA}, IB)"
_SWS_DYR = {34: "{BARRA} 'USRSWS' {M}", 36: "{BARRA} 'USRSWS2' '{ID}' {M}"}
_SWS_BARRA = {34: ("IB = MC", "IX = NSWICH(MC)"), 36: ("IB = {NUMSWS}", "IX = MC")}
_SWS_FUERA = {34: "IX == 0 .OR. .NOT. BTEST(SWSHMD(MAX(IX, 1)), SWSTBT)", 36: ".NOT. SWSSTAT(IX)"}
_NOMBRE_AUX = ("SELECT CASE (IDVT)", "CASE (1)", "   EQ = {DC2NAM:IDVX}", "CASE (2)", "   EQ = {MDCNAM:IDVX}", "CASE (3)", "   EQ = {VSCNAM:IDVX}",
               "CASE DEFAULT", "   EQ = {FCNAME:IDVX}", "END SELECT")


def _cct(e, **cambia):
    """El mismo equipo visto por un modelo de protección u otro tipo, que tiene sus datos en STRTCCT."""
    r = Equipo.__new__(Equipo)
    r.__dict__.update(e.__dict__, indices="STRTCCT", **cambia)
    return r


EQUIPOS = OrderedDict([
    ("MAQ", Equipo("Máquina", indices="STRTIN", campos=("BARRA", "ID"), registro=_USR % "USRMDL", barra="IB = {NUMTRM}", fuera="IB <= 0", **_MAQ)),
    ("XMAQ", Equipo("Máquinas de alta y baja presión", indices="STRTIN", campos=("BARRA", "ID", "BARRA_LP", "ID_LP"),
                    registro=_USR % "USRMDL" + " {BARRA_LP} '{ID_LP}'", barra=("IB = {NUMTRM}", "MB = IBITS({MACNUM:ISLOT}, 16, 16)"), fuera="IB <= 0",
                    lee={"BARRA_LP": "NUMBUS(ABS({NUMTRM:MB}))", "ID_LP": "{MACHID:MB}"}, enteros=("MB",), **_MAQ)),
    ("EOL", Equipo("Máquina eólica o solar", indices="WSTRTIN", campos=("BARRA", "ID"), registro=_USR % "USRMDL",
                   barra=("IB = ABS({NUMTRM})", "IX = {WNDNUM}"), fuera=_FUERA_MAQ, enteros=("IX",), **_MAQ)),
    ("CARGA", Equipo("Carga", "LD", _CARGA, ("BARRA", "ID"), "{BARRA} 'USRLOD' '{ID}' {M} 0", "IB = {NUMLOD}", "IB <= 0", ("ISLOT", "ISLOT2"),
                     id="{LOADID}")),
    ("LINEA", Equipo("Línea", "KM", "RLSTRT", ("BARRA", "BARRA2", "ID", "RS"), "{BARRA} 'USRREL' {BARRA2} '{ID}' {RS} {M} 0", _IB_ICON, "IB <= 0",
                     ("RS", "ISLOT"), "{#BARRA}", "{#ID}", guarda=("BARRA", "BARRA2", "ID"), lee={"RS": "RS"})),
    ("AUX", Equipo("Señal auxiliar de cc o FACTS", "IDVX", "STRTAU", ("NOMBRE", "TIPO", "PUNTO"), "'{NOMBRE}' 'USRAUX' {TIPO} {PUNTO} {M}", "IB = 0",
                   args=("IDVT", "ISGX", "ISLOT"), numero="IDVX", id="EQ", lee={"TIPO": "IDVT", "PUNTO": "ISGX"}, previo=_NOMBRE_AUX, largo=12)),
    ("DC2", Equipo("Línea de cc de dos terminales", "IDC", "STRT2D", ("NOMBRE",), "'{NOMBRE}' 'USRDCL' {M}", ("IB = {IPR}", "IB2 = {IPI}"),
                   "IB <= 0 .OR. {MDC} == 0", id="{DC2NAM}", enteros=("IB2",), largo=12)),
    ("MTDC", Equipo("Línea de cc multiterminal", "IDC", "STRTMD", ("NOMBRE",), "'{NOMBRE}' 'USRDCL' {M}", "IB = {ACBUS:1, IDC}", "IB <= 0",
                    id="{MDCNAM}", largo=12)),
    ("VSC", Equipo("Línea de cc VSC", "IDC", "STRTVS", ("NOMBRE",), "'{NOMBRE}' 'USRDCL' {M}", ("IB = {VSCCNV:1, IDC}", "IB2 = {VSCCNV:2, IDC}"),
                   "IB <= 0 .OR. {VSCMDC} == 0", id="{VSCNAM}", enteros=("IB2",), largo=12)),
    ("FACTS", Equipo("FACTS", "IDX", "STRTFC", ("NOMBRE",), "'{NOMBRE}' 'USRFCT' {M}", "IB = {FCSBUS}",
                     {34: "IB <= 0 .OR. BTEST(FCSTAT(IDX), BLOKBT)", 36: "IB <= 0 .OR. FCTSTAT(IDX)"}, id="{FCNAME}", largo=12)),
    ("SHUNT", Equipo("Shunt controlado", "MC", "STRTSS", ("BARRA", "ID"), _SWS_DYR, _SWS_BARRA, _SWS_FUERA, enteros=("IX",),
                     id={34: "'  '", 36: "{SWSHID}"})),
    ("IND", Equipo("Máquina de inducción", "IMC", "STRTIM", ("BARRA", "ID"), _USR % "USRIMC", "IB = {NUMIMC}", "IB <= 0", id="{#ID}", guarda=("ID",))),
    ("RAMA", Equipo("Rama", "KM", "STRTCCT", ("BARRA", "BARRA2", "ID"), "{BARRA} 'USRBRN' {BARRA2} '{ID}' {M}", _IB_ICON, "IB <= 0",
                    numero="{#BARRA}", id="{#ID}", cabeza=("BARRA", "BARRA2", "ID"))),
    ("TRAFO2", Equipo("Transformador de dos arrollamientos", "KM", "STRTCCT", ("BARRA", "BARRA2", "ID"), "{BARRA} 'USR2WT' {BARRA2} '{ID}' {M}",
                      _IB_ICON, "IB <= 0", numero="{#BARRA}", id="{#ID}", cabeza=("BARRA", "BARRA2", "ID"))),
    ("TRAFO3", Equipo("Transformador de tres arrollamientos", "KM", "STRTCCT", ("BARRA", "BARRA2", "BARRA3", "ID"),
                      "{BARRA} 'USR3WT' {BARRA2} {BARRA3} '{ID}' {M}", _IB_ICON, "IB <= 0", numero="{#BARRA}", id="{#ID}",
                      cabeza=("BARRA", "BARRA2", "BARRA3", "ID"))),
    ("BUS", Equipo("Barra", "KM", "STRTCCT", ("BARRA",), "{BARRA} 'USRBUS' {M}", "IB = KM", "IB <= 0 .OR. {JCODE:MAX(IB, 1)} > 3")),
    ("MISC", Equipo("Ninguno (misceláneo)", "MINS", "STRTCCT", ("INSTANCIA",), "{INSTANCIA} 'USRMSC' {M}", "IB = 0", numero="MINS",
                    lee={"INSTANCIA": "MINS"})),
])
EQUIPOS["MAQP"] = _cct(EQUIPOS["MAQ"], _barra="IB = ABS({NUMTRM})", _fuera=_FUERA_MAQ)      # el signo de NUMTRM no dice nada en las eólicas y solares
for _n in ("DC2", "MTDC", "VSC", "FACTS", "SHUNT", "IND"):
    EQUIPOS[_n + "P"] = _cct(EQUIPOS[_n])
EQUIPOS["CARGAP"] = _cct(EQUIPOS["CARGA"], args=("ISLOT",), _registro="{BARRA} 'USRLOD' '{ID}' {M} 0")
