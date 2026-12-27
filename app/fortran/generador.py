"""Genera el Fortran y el registro .dyr de un documento. Devuelve texto: no escribe archivos."""
import textwrap
import unicodedata
from collections import namedtuple

from ..catalogo import CLASES, ENTRADAS, SALIDAS
from ..nucleo.documento import NOMBRE
from ..nucleo.expresiones import ErrorExpresion, nombres_en, nombres_param, puntos, real, traducir
from ..nucleo.redes import Mensaje, Redes
from . import bloques as B
from .dialecto import Dialecto, pos
from .orden import LazoAlgebraico, ordenar

Resultado = namedtuple("Resultado", "codigo dyr mensajes")
PASIVOS = ("ETIQUETA",)
RESERVADOS = {"REVISA", "SATURA", "INV_SATURA", "CONTROL_SATURA", "TABLA", "INV_TABLA", "CONTROL_TABLA"}   # subprogramas propios


def generar(doc, version=36):
    g = _Generador(doc, Dialecto(version))
    return g.generar()


def ascii_(t):
    return unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().replace("\n", " ")


def cadena(t):
    return "'%s'" % ascii_(t).replace("'", "''")


class _Generador:
    def __init__(self, doc, dialecto):
        self.doc, self.d = doc, dialecto
        self.mensajes = []

    def error(self, texto, id=None):
        self.mensajes.append(Mensaje("error", texto, id))

    def aviso(self, texto, id=None):
        self.mensajes.append(Mensaje("aviso", texto, id))

    @property
    def fallo(self):
        return any(m.nivel == "error" for m in self.mensajes)

    # ------------------------------------------------------------------------------------------------------------------
    def generar(self):
        self._planilla()
        self._parametros()
        self._red()
        if self.fallo:
            return Resultado("", self._dyr() if not self._mal_planilla else "", self.mensajes)
        try:
            self.pasos = ordenar([c.id for c in self.activos], self.previos,
                                 lambda i: self.doc.componentes[i].bloque.corta and not self._tiempo_nulo(i))
        except LazoAlgebraico as e:
            self.error("Lazo sin integrador ni primer orden que lo corte: %s" % e, e.camino[0])
            return Resultado("", self._dyr(), self.mensajes)
        inicio = self._inicio()
        if self.fallo:
            return Resultado("", self._dyr(), self.mensajes)
        return Resultado(self._fuente(inicio), self._dyr(), self.mensajes)

    # ---- controles ---------------------------------------------------------------------------------------------------
    def _planilla(self):
        doc = self.doc
        if not NOMBRE.match(doc.nombre) or len(doc.nombre) > 16:
            self.error("Nombre de modelo no válido: letras, números y _, hasta 16, empezando con letra")
        elif doc.nombre in RESERVADOS:
            self.error("El modelo no se puede llamar %s: es una función del código generado" % doc.nombre)
        self.lugar, self.valor, antes = {}, {}, len(self.mensajes)
        for clase, filas in (("CON", doc.con), ("ICON", doc.icon)):
            for n, f in enumerate(filas):
                if not NOMBRE.match(f.nombre):
                    self.error("%s, fila %d: nombre no válido «%s»" % (clase, n + 1, f.nombre))
                    continue
                if f.nombre in self.lugar:
                    self.error("«%s» está repetido en la planilla" % f.nombre)
                self.lugar[f.nombre] = (clase, n)
                try:
                    self.valor[f.nombre] = float(f.valor) if clase == "CON" else int(str(f.valor).strip())
                    real(self.valor[f.nombre])
                except (ValueError, OverflowError):
                    self.error("%s %s: valor no válido «%s»" % (clase, f.nombre, f.valor))
        self._mal_planilla = len(self.mensajes) > antes

    def _acceso(self, nombre):
        if nombre not in self.lugar:
            raise ErrorExpresion("«%s» no está en la planilla de CON e ICON" % nombre)
        clase, n = self.lugar[nombre]
        return self.d.con(n) if clase == "CON" else "REAL(%s)" % self.d.icon(n)

    def _parametros(self):
        self.p, usados = {}, set()
        for c in self.doc.componentes.values():
            q = self.p[c.id] = {}
            for p in c.bloque.parametros:
                v = str(c.params.get(p.nombre, ""))
                if p.clase == "opcion" and v not in p.opciones:
                    self.error("%s: %s no admite «%s»" % (c.id, p.nombre, v), c.id)
                elif p.clase == "expresion" and not (p.nombre in ("VMAX", "VMIN") and c.bloque.limitable and not c.limitado):
                    usados |= nombres_en(v)
                    try:
                        q[p.nombre] = traducir(v, self._acceso)
                    except ErrorExpresion as e:
                        self.error("%s: %s %s" % (c.id, p.nombre, e), c.id)
                elif p.clase == "puntos":
                    usados |= nombres_param(p, v)
                    try:
                        q[p.nombre] = tuple([traducir(x, self._acceso) for x in eje] for eje in zip(*puntos(v)))
                    except ErrorExpresion as e:
                        self.error("%s: %s" % (c.id, e), c.id)
                elif p.clase == "icon":
                    v = v.strip().upper()
                    usados.add(v)
                    if self.lugar.get(v, ("",))[0] != "ICON":
                        self.error("%s: elegir un ICON de la planilla" % c.id, c.id)
                    else:
                        q[p.nombre] = self.d.icon(self.lugar[v][1])
            if c.tipo == "SUMADOR" and (not c.params["SIGNOS"] or set(c.params["SIGNOS"]) - set("+-")
                                        or len(c.params["SIGNOS"]) > 8):
                self.error("%s: los signos son + o -, de 1 a 8" % c.id, c.id)
            if c.tipo == "ETIQUETA" and not c.params["NOMBRE"].strip():
                self.error("%s: falta el nombre de la etiqueta" % c.id, c.id)
            if c.tipo in ("MAXIMO", "MINIMO") and c.params["ENTRADAS"].strip() not in list("2345678"):
                self.error("%s: la cantidad de entradas va de 2 a 8" % c.id, c.id)
        for n in self.lugar:
            if n not in usados:
                self.aviso("%s %s no se usa en el diagrama" % (self.lugar[n][0], n))

    def _numero(self, c, nombre):
        return self._cuenta(c.params[nombre])

    def _cuenta(self, texto):
        """Valor de una expresión con los datos de la planilla, o None."""
        try:
            t = traducir(texto, lambda n: "(%r)" % float(self.valor[n]))
            return float(eval(t, {"__builtins__": {}}))
        except (ErrorExpresion, KeyError, ArithmeticError, SyntaxError, TypeError):
            return None

    def _tiempo_nulo(self, id):
        return self._numero(self.doc.componentes[id], "T") == 0.0

    def _red(self):
        doc = self.doc
        redes = Redes(doc)
        self.mensajes += redes.mensajes()
        self.activos = [c for c in doc.componentes.values() if c.tipo not in PASIVOS]
        self.ent, self.sal, self.previos = {}, {}, {}
        for c in self.activos:
            ps = c.bloque.puertos(c.params)
            self.ent[c.id] = [redes.red_de[(c.id, p.nombre)] for p in ps if p.sentido == "E"]
            s = [redes.red_de[(c.id, p.nombre)] for p in ps if p.sentido == "S"]
            self.sal[c.id] = s[0] if s else None
            self.previos[c.id] = [e[0] for e in (redes.emisor.get(r) for r in self.ent[c.id]) if e]
        self.nombre_red = {r: "V_" + e[0] for r, e in redes.emisor.items() if e}
        salidas = [c for c in self.activos if c.tipo == "SALIDA"]
        if not salidas:
            self.error("El modelo no tiene ninguna salida a PSSE")
        vistas = {}
        for c in salidas:
            s = c.params["SENAL"]
            if s in vistas:
                self.error("%s: la señal %s ya la escribe %s" % (c.id, s, vistas[s]), c.id)
            vistas[s] = c.id
            if s in SALIDAS and s not in CLASES[doc.clase].salidas:
                self.aviso("%s: %s no es la salida habitual de esta clase de modelo" % (c.id, s), c.id)
        for c in self.activos:
            if c.limitado or c.tipo == "LIMITADOR":
                a, b = self._numero(c, "VMAX"), self._numero(c, "VMIN")
                if a is not None and b is not None and a < b:
                    self.error("%s: el límite superior es menor que el inferior" % c.id, c.id)
            if c.tipo in B.CON_DATOS:
                self._curva(c)
            for p in {"GANANCIA": ("K",), "RETARDO": ("K",), "ADELANTO": ("K",), "INTEGRADOR": ("T",),
                      "WASHOUT": ("T",)}.get(c.tipo, ()):
                if self._numero(c, p) == 0.0:
                    self.error("%s: %s no puede ser cero" % (c.id, p), c.id)
        n = 0
        self.k = {}
        for c in self.activos:
            self.k[c.id] = [n + i for i in range(len(c.bloque.estados))]
            n += len(c.bloque.estados)
        self.ns = n
        self.l = {v: i for i, v in enumerate(doc.orden_var)}
        self.nv = len(doc.orden_var)

    def _curva(self, c):
        """Los mismos controles que hace el código en MODE 1, pero antes de compilar."""
        if c.tipo == "TABLA":
            try:
                x, y = ([self._cuenta(t) for t in eje] for eje in zip(*puntos(c.params["PUNTOS"])))
            except ErrorExpresion:
                return
            if None not in x and any(b <= a for a, b in zip(x, x[1:])):
                self.error("%s: los X de la tabla tienen que ir de menor a mayor" % c.id, c.id)
            self.repite = getattr(self, "repite", set())
            if None not in y and len({(b > a) - (b < a) for a, b in zip(y, y[1:])}) > 1:
                self.repite.add(c.id)
            return
        v = [self._numero(c, n) for n in ("E1", "SE1", "E2", "SE2")]
        if None in v or v[1] == v[3] == 0:
            return
        e1, s1, e2, s2 = v
        if e1 <= 0 or e2 <= e1 or s1 < 0 or e2 * s2 <= e1 * s1:
            self.error("%s: tiene que ser 0 < E1 < E2 y E1·SE(E1) < E2·SE(E2)" % c.id, c.id)
        elif s1 == 0 and c.params["FORMA"] != "CUADRATICA":
            self.error("%s: con esta curva SE(E1) no puede ser cero" % c.id, c.id)

    # ---- cálculo (MODE 2 y 3) ----------------------------------------------------------------------------------------
    def _ks(self, id):
        return [pos("K", n) for n in self.k[id]]

    def _calculo(self, modo):
        r = []
        for accion, id in self.pasos:
            c = self.doc.componentes[id]
            p = self.p[id]
            e = [self.nombre_red[x] for x in self.ent[id]]
            v = self.nombre_red.get(self.sal[id]) if self.sal[id] is not None else None
            if accion == "salida":
                x = self.d.lee("STATE", self._ks(id)[0])
                r.append("%s = %s" % (v, B.acotar(x, p) if c.limitado else x))
            elif c.bloque.funcion:
                r.append("%s = %s" % ("AUX" if accion == "estado" else v, B.funcion(c, p, modo, e[0], self._ks(id))))
            elif c.tipo in ("ENTRADA", "CONSTANTE", "REFERENCIA"):
                r.append("%s = %s" % (v, self._fuente_senal(c)))
            elif c.tipo in ("SALIDA", "SCOPE"):
                if modo == 3:
                    r.append(self._escribe(c, e[0]))
            else:
                r.append("%s = %s" % (v, B.directo(c, p, e)))
        return r

    def _fuente_senal(self, c):
        if c.tipo == "ENTRADA":
            return self.d.senal(ENTRADAS[c.params["SENAL"]].lee)
        if c.tipo == "CONSTANTE":
            return self.p[c.id]["VALOR"]
        return self.d.lee("VAR", pos("L", self.l[c.id]))

    def _escribe(self, c, x):
        if c.tipo == "SALIDA":
            return self.d.pone(c.params["SENAL"], "MC", x)
        return self.d.pone("VAR", pos("L", self.l[c.id]), x)

    # ---- inicialización (MODE 1) -------------------------------------------------------------------------------------
    def _inicio(self):
        """Parte de lo que PSSE ya conoce (salidas EFD y PMECH, señales medidas y constantes) y despeja el resto."""
        self.r, self.sabe = [], set()
        for c in self.activos:
            if c.tipo in B.CON_DATOS:
                self.r.append(B.control(c, self.p[c.id]))
                self._revisa(c)
        pendientes, fin = [], []
        for c in self.activos:
            if c.tipo == "SALIDA" and SALIDAS[c.params["SENAL"]].conocida:
                self._define(self.ent[c.id][0], self.d.lee(c.params["SENAL"], "MC"))
            elif c.tipo in ("SALIDA", "SCOPE"):
                fin.append(c)
            elif c.tipo == "REFERENCIA" or (c.tipo == "ENTRADA" and ENTRADAS[c.params["SENAL"]].referencia):
                fin.append(c)
            else:
                pendientes.append(c)
        while pendientes:
            antes = len(pendientes)
            pendientes = [c for c in pendientes if not self._paso(c)]
            if len(pendientes) == antes and not self._supone(pendientes):
                break
        faltan = {x for c in self.activos for x in self.ent[c.id] + [self.sal[c.id]] if x is not None and x not in self.sabe}
        if pendientes or faltan:
            ids = [c.id for c in pendientes] or [self.nombre_red[x][2:] for x in sorted(faltan)]
            self.error("No se puede calcular el valor inicial de: %s. Falta una referencia que se despeje, o sobra una"
                       % ", ".join(ids), ids[0])
        if self.fallo:
            return []
        for c in fin:
            if c.tipo in ("SALIDA", "SCOPE"):
                self.r.append(self._escribe(c, self.nombre_red[self.ent[c.id][0]]))
            elif c.tipo == "REFERENCIA":
                self.r.append(self.d.pone("VAR", pos("L", self.l[c.id]), self.nombre_red[self.sal[c.id]]))
            else:
                self.r.append(self.d.pone(c.params["SENAL"], "MC", self.nombre_red[self.sal[c.id]]))
        return self.r

    def _define(self, red, expr):
        self.r.append("%s = %s" % (self.nombre_red[red], expr))
        self.sabe.add(red)

    def _sobra(self, c):
        self.aviso("%s: la condición inicial queda sobredeterminada; el modelo puede arrancar fuera de régimen" % c.id, c.id)

    def _paso(self, c):
        """Intenta resolver un bloque. True si ya no queda nada por hacer con él."""
        p, ent, sal = self.p[c.id], self.ent[c.id], self.sal[c.id]
        v = self.nombre_red.get(sal)
        e = [self.nombre_red[x] for x in ent]
        falta = [i for i, x in enumerate(ent) if x not in self.sabe]
        listo = sal in self.sabe
        if c.tipo in ("ENTRADA", "CONSTANTE"):
            if listo:
                self._sobra(c)
            else:
                self._define(sal, self._fuente_senal(c))
            return True
        if not c.bloque.funcion:
            if not falta and not listo:
                self._define(sal, B.directo(c, p, e))
            elif not falta:
                self._sobra(c)
            elif listo and len(set(ent[i] for i in falta)) == 1 and len(falta) == 1:
                if c.tipo == "SELECTOR":
                    self.aviso("%s: al inicializar se supone elegida la entrada E%d" % (c.id, falta[0] + 1), c.id)
                if c.id in getattr(self, "repite", ()):
                    self.aviso("%s: al inicializar, si un valor se repite en la tabla se toma el X del primer tramo" % c.id, c.id)
                self._define(ent[falta[0]], B.inverso(c, p, e, falta[0], v))
                if c.tipo in B.CON_DATOS:
                    self._revisa(c)
            else:
                return False
            return True
        ks = self._ks(c.id)
        if c.tipo == "WASHOUT":
            if not listo:                       # en régimen la salida es cero, aunque todavía no se conozca la entrada
                self._define(sal, "0.0")
                return self._paso_washout(c, p, e, falta, ks)
            if c.id not in getattr(self, "_cero", set()):
                self._sobra(c)
            return self._paso_washout(c, p, e, falta, ks)
        if not listo and not falta and c.tipo not in B.INTEGRAN:
            x = "%s * %s" % (B.F(p["K"]), e[0])
            self._define(sal, B.acotar(x, p) if c.limitado else x)
            self._estado(c, "AUX", v, ks)
            return True
        if listo:
            if falta:
                self._estado(c, e[0], v, ks)
                self.sabe.add(ent[0])
            else:
                self._estado(c, "AUX", v, ks)
                self._sobra(c)
            return True
        return False

    def _paso_washout(self, c, p, e, falta, ks):
        self._cero = getattr(self, "_cero", set()) | {c.id}
        if falta:
            return False
        self.r.append("AUX = " + B.funcion(c, p, 1, e[0], ks))
        self._revisa(c)
        return True

    def _estado(self, c, destino, v, ks):
        self.r.append("%s = %s" % (destino, B.funcion(c, self.p[c.id], 1, v, ks)))
        self._revisa(c)

    def _revisa(self, c):
        self.r.append("CALL REVISA(IERR, %s)" % cadena(c.id))

    def _supone(self, pendientes):
        """Sin avance: un integrador con límites descansa en el límite hacia donde lo lleva su entrada; si tampoco se conoce la
        entrada, en régimen vale cero."""
        for c in pendientes:
            if c.tipo in B.INTEGRAN and c.limitado and self.ent[c.id][0] in self.sabe:
                p, u = self.p[c.id], self.nombre_red[self.ent[c.id][0]]
                v = self.nombre_red[self.sal[c.id]]
                self._define(self.sal[c.id], B.acotar("0.0", p))
                self.r.append("IF (%s > 0.0) %s = %s" % (u, v, p["VMAX"]))
                self.r.append("IF (%s < 0.0) %s = %s" % (u, v, p["VMIN"]))
                self._estado(c, "AUX", v, self._ks(c.id))
                pendientes.remove(c)
                return True
        for c in pendientes:
            if c.tipo in B.INTEGRAN and self.ent[c.id][0] not in self.sabe:
                self._define(self.ent[c.id][0], "0.0")
                return True
        return False

    # ---- texto -------------------------------------------------------------------------------------------------------
    def _filas(self):
        """(clase, letra, [(nombre, descripción)])"""
        d = self.doc
        var = []
        for v in d.orden_var:
            var.append((v, d.componentes[v].params["DESCRIPCION"] or v))
        return [("CON", "J", [(f.nombre, _une(f.descripcion, f.unidad)) for f in d.con]),
                ("ICON", "M", [(f.nombre, f.descripcion) for f in d.icon]),
                ("STATE", "K", [(i, t) for i, _, t in d.estados()]),
                ("VAR", "L", var)]

    def _fuente(self, inicio):
        d, doc = self.d, self.doc
        nc, ni = len(doc.con), len(doc.icon)
        s = ["!" + "-" * 78, "! %s - %s" % (doc.nombre, ascii_(doc.descripcion) or ascii_(CLASES[doc.clase].descripcion)),
             "! Generado por el editor de modelos para PSSE %d. Los cambios se hacen en el diagrama." % d.version, "!",
             "! USRMDL IC=%d IT=0  NICON=%d NCON=%d NSTATE=%d NVAR=%d" % (doc.ic, ni, nc, self.ns, self.nv)]
        for clase, letra, filas in self._filas():
            for n, (nom, des) in enumerate(filas):
                s.append(("!   %-12s %-14s %s" % ("%s(%s)" % (clase, pos(letra, n)), nom, ascii_(des))).rstrip())
        s += ["!" + "-" * 78, "SUBROUTINE %s(MC, ISLOT)" % doc.nombre, ""]
        c = s.append
        for x in d.inicio:
            c("   " + x if x else "")
        c("")
        c("   INTEGER MC, ISLOT, J, K, L, M, IB, IERR, N")
        if d.nuevo:
            c("   INTEGER MODE")
        c("   REAL AUX")
        vs = sorted(set(self.nombre_red.values()))
        for i in range(0, len(vs), 5):
            c("   REAL " + ", ".join(vs[i:i + 5]))
        c("")
        if d.nuevo:
            c("   MODE = GET_MODE()")
        c("   IF (MODE == 8) THEN")
        for clase, _, filas in self._filas():
            if clase in d.describe:
                for n, (nom, des) in enumerate(filas):
                    t = cadena("%s: %s" % (nom, des) if des and des != nom else nom)
                    c("      " + d.pone(clase + "_DSCRPT", str(n + 1), t))
        c("      RETURN")
        c("   END IF")
        c("")
        for n, x in enumerate("JKLM"):
            c("   %s = %s" % (x, d.lee("STRTIN", "%d, ISLOT" % (n + 1))))
        c("   IB = " + d.lee("NUMTRM", "MC"))
        c("")
        c("   IF (MODE <= 4) THEN")
        c("      IF (IB <= 0) RETURN")
        c("      IF (%s) THEN" % d.escalar("MIDTRM"))
        c("         CALL NOTMID")
        c("         RETURN")
        c("      END IF")
        c("   END IF")
        c("")
        c("   SELECT CASE (MODE)")
        for modo, titulo, cuerpo in ((1, "condiciones iniciales", inicio), (2, "derivadas", self._calculo(2)),
                                     (3, "salidas", self._calculo(3))):
            c("   CASE (%d)      ! %s" % (modo, titulo))
            s += ["      " + x for x in cuerpo]
        c("   CASE (4)      ! cantidad de estados")
        if self.ns:
            u = pos("K", self.ns - 1)
            c("      " + ("IF (%s > GET_NINTEG()) CALL SET_NINTEG(%s)" % (u, u) if d.nuevo
                          else "NINTEG = MAX(NINTEG, %s)" % u))
        c("   CASE (5)      ! DOCU")
        s += ["      " + x for x in self._docu()]
        c("   CASE (6)      ! DYDA")
        s += ["      " + x for x in self._dyda()]
        c("   END SELECT")
        c("")
        s += self._revisa_sub()
        c("END SUBROUTINE %s" % doc.nombre)
        return "\n".join(y for x in s for y in _parte(x)) + "\n"

    def _informe(self, formato, *lista):
        return ["WRITE(DBUF01, %s) %s" % (formato, ", ".join(lista)) if lista else "WRITE(DBUF01, %s)" % formato,
                "CALL REPORTS(%s, DBUF01, 1)" % self.d.escalar("IPRT")]

    def _docu(self):
        def rango(letra, n):
            return "%s, %s" % (letra, pos(letra, n - 1)) if n else "0, 0"
        doc = self.doc
        r = ["CALL docuHeading", "CALL SHOW_MODEL_INDICIES(%s, %s, %s, %s, 0, 0)" % (
            rango("M", len(doc.icon)), rango("J", len(doc.con)), rango("K", self.ns), rango("L", self.nv))]
        for n, f in enumerate(doc.icon):
            r += self._informe("'(3X,A,T24,I12)'", cadena(f.nombre), self.d.icon(n))
        for n, f in enumerate(doc.con):
            r += self._informe("'(3X,A,T24,G14.6)'", cadena(f.nombre), self.d.con(n))
        return r

    def _dyda(self):
        doc, d = self.doc, self.d
        r = self._informe("'(I7,A,A,A)'", "NUMBUS(ABS(IB))", "' ''USRMDL'' '''", "TRIM(%s)" % d.lee("MACHID", "MC"),
                          cadena("' '%s' %d 0 %d %d %d %d" % (doc.nombre, doc.ic, len(doc.icon), len(doc.con), self.ns, self.nv)))
        for clase, letra, n, f, por in (("ICON", "M", len(doc.icon), "I11", 6), ("CON", "J", len(doc.con), "G15.8", 5)):
            if n:
                r.append("DO N = 0, %d, %d" % (n - 1, por))
                r += ["   " + x for x in self._informe(
                    "'(7X,%d(%s,1X))'" % (por, f), "(%s, IERR = N, MIN(N + %d, %d))" % (d.lee(clase, letra + "+IERR"), por - 1, n - 1))]
                r.append("END DO")
        return r + self._informe("'(7X,A)'", "'/'")

    def _revisa_sub(self):
        tipos = {c.tipo for c in self.activos} & set(B.CON_DATOS)
        if not self.ns and not tipos:
            return []
        s = """
        CONTAINS

           SUBROUTINE REVISA(IER, BLOQUE)
              ! avisa si un bloque arranca fuera de sus limites o con un dato que no permite inicializarlo
              INTEGER, INTENT(IN) :: IER
              CHARACTER(LEN=*), INTENT(IN) :: BLOQUE
              CHARACTER(LEN=40) :: TXT
              SELECT CASE (IER)
              CASE (1)
                 TXT = 'arranca por encima del limite superior'
              CASE (2)
                 TXT = 'arranca por debajo del limite inferior'
              CASE (3)
                 TXT = 'tiene ganancia cero'
              CASE (4)
                 TXT = 'tiene datos de la curva no validos'
              CASE (5)
                 TXT = 'no llega al valor inicial con su curva'
              CASE DEFAULT
                 RETURN
              END SELECT
              WRITE(DBUF01, '(A,I7,1X,5A)') ' %s en ', NUMBUS(ABS(IB)), TRIM(%s), ': ', BLOQUE, ' ', TRIM(TXT)
              CALL REPORTS(%s, DBUF01, 1)
           END SUBROUTINE REVISA
        """ % (self.doc.nombre, self.d.lee("MACHID", "MC"), self.d.escalar("IPRT"))
        return (textwrap.dedent(s).strip() + "\n" + "".join(B.AUXILIARES[t] for t in sorted(tipos))).split("\n") + (
            [] if tipos else [""])

    def _dyr(self):
        doc = self.doc
        ns = sum(len(c.bloque.estados) for c in doc.componentes.values())
        s = ["%s 'USRMDL' '%s' '%s' %d 0 %d %d %d %d" % (doc.barra, doc.maquina, doc.nombre, doc.ic, len(doc.icon), len(doc.con),
                                                       ns, len(doc.orden_var))]
        datos = [str(self.valor[f.nombre]) for f in doc.icon] + [real(self.valor[f.nombre]) for f in doc.con]
        s += ["   " + "  ".join(datos[i:i + 6]) for i in range(0, len(datos), 6)]
        return "\n".join(s) + " /\n"


def _une(descripcion, unidad):
    return ("%s (%s)" % (descripcion, unidad) if descripcion and unidad else descripcion or unidad)


def _parte(linea, largo=120):
    """Corta con & las líneas largas, siempre en un espacio fuera de comillas."""
    if len(linea) <= largo or linea.lstrip().startswith("!"):
        return [linea[:132]]
    sangria = " " * (len(linea) - len(linea.lstrip()) + 3)
    r = []
    while len(linea) > largo:
        dentro, corte = False, 0
        for i, ch in enumerate(linea[:largo]):
            if ch == "'":
                dentro = not dentro
            elif ch == " " and not dentro and i > len(sangria):
                corte = i
        if not corte:
            break
        r.append(linea[:corte] + " &")
        linea = sangria + linea[corte + 1:]
    return r + [linea]
