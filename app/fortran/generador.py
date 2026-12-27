"""Genera el Fortran y el registro .dyr de un documento. Devuelve texto: no escribe archivos."""
import re
import textwrap
import unicodedata
from collections import namedtuple

from ..catalogo import CABEZA, CAMPOS, CLASES, ENTRADAS, EQUIPOS, INICIAL_CC, JUEGOS, OPCIONALES, SALIDAS, TIMERS
from ..nucleo.documento import NOMBRE
from ..nucleo.expresiones import ErrorExpresion, nombres_en, nombres_param, puntos, real, texto_de, traducir, valor_icon
from ..nucleo.plano import aplanar
from ..nucleo.redes import Mensaje, Redes
from ..nucleo.tipos import tipos as tipos_de_red
from . import bloques as B
from . import propio as P
from . import red as R
from . import mensaje, timer
from .dialecto import Dialecto, pos
from .orden import LazoAlgebraico, lazo, ordenar

Resultado = namedtuple("Resultado", "codigo dyr mensajes senales finales")   # senales: [(texto, id)] de cada salida
#                                                                     del diagrama; finales: números (desde 1) de las que van a PSSE
FORMAS = ("escalon", "rampa", "pulso", "seno")
PASIVOS = ("ETIQUETA", "NOTA")
FUENTES = ("ENTRADA", "BARRA", "RAMA")      # lo que se mide en PSSE
RESERVADOS = {"REVISA", "SATURA", "INV_SATURA", "CONTROL_SATURA", "TABLA", "INV_TABLA", "CONTROL_TABLA", "PRUEBA", "TXT_REAL", "TXT_ENTERO"} | {"AVISA", "INYECTA", "ARRANCA"} | set(R.FUNCIONES) | P.RUTINAS   # subprogramas propios


def generar(doc, version=36, prueba=None, lugar=None):
    """prueba: None para el modelo final. Con un diccionario (senal, solo, forma, amp, par) da la versión de ensayo: registra todas las
    señales y suma una perturbación a la elegida (número desde 1; 0, ninguna). `solo` congela las entradas y no escribe en la máquina.
    El código no depende de esos valores: van en el .dyr. lugar: dónde se conecta, si no es el del documento."""
    p = aplanar(doc)
    g = _Generador(p.doc, version, prueba, lugar)
    g.origen = p.origen
    g.mensajes += p.mensajes
    if p.doc.componentes.keys() != doc.componentes.keys():
        g.arriba = Redes(doc).mensajes()
    r = g.generar()
    # los mensajes de adentro de un bloque llevan al bloque que se ve en el diagrama
    return r._replace(mensajes=[m._replace(id=p.origen.get(m.id, m.id)) for m in r.mensajes])


def ascii_(t):
    return unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().replace("\n", " ")


def cadena(t):
    return "'%s'" % ascii_(t).replace("'", "''")


class _Generador:
    def __init__(self, doc, version, prueba=None, lugar=None):
        self.doc, self.prueba = doc, prueba
        self.clase, self.sitio = CLASES[doc.clase], dict(doc.lugar, **(lugar or {}))
        self.q = EQUIPOS[self.clase.equipo]
        n = len(doc.icon)                  # los datos de identificación van después de los ICON del usuario
        self.d = Dialecto(version, self.q.var, {k: ("%s" if CAMPOS[k].clase == "barra" else "CHRICN|%s") % pos("M", n + i)
                                                for i, k in enumerate(self.q.guarda)})
        self.d.guarda = {k: self.d.lee("CHRICN", x[7:]) if x.startswith("CHRICN|") else self.d.lee("ICON", x) for k, x in self.d.guarda.items()}
        if self.q.cabeza:
            self.d.guarda.update({k: CABEZA[k] + ("(ISLOT)(1:2)" if k == "ID" else "(ISLOT)") for k in self.q.cabeza})
            self.d.modulo = ["USE DYNAMICS, ONLY: " + ", ".join(CABEZA[k] for k in self.q.cabeza)]
        self.modo = self.clase.modo
        self.reserva = R.RESERVA.get(self.clase.equipo, ()) if self.modo in ("inyecta", "control") else ()
        self.mensajes, self.arriba, self.senales, self.final = [], None, [], []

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
        if not self.fallo:
            self._red()
        if self.fallo:
            return Resultado("", self._dyr() if not self._mal_planilla else "", self.mensajes, self.senales, self.final)
        try:
            self.pasos = ordenar([c.id for c in self.activos], self.previos,
                                 lambda i: self.doc.componentes[i].bloque.corta and not self._tiempo_nulo(i))
        except LazoAlgebraico as e:
            self.error("Lazo sin integrador ni primer orden que lo corte: %s" % e, e.camino[0])
            return Resultado("", self._dyr(), self.mensajes, self.senales, self.final)
        inicio = self._inicio()
        if self.fallo:
            return Resultado("", self._dyr(), self.mensajes, self.senales, self.final)
        return Resultado(self._fuente(inicio), self._dyr(), self.mensajes, self.senales, self.final)

    # ---- controles ---------------------------------------------------------------------------------------------------
    def _planilla(self):
        doc = self.doc
        if not NOMBRE.match(doc.nombre) or len(doc.nombre) > 16:
            self.error("Nombre de modelo no válido: letras, números y _, hasta 16, empezando con letra")
        elif self.modo in ("rele", "inyecta") and doc.nombre.startswith("T"):
            self.error("El nombre de este modelo no puede empezar con T: su T-ENTRY se llama %s" % self._tentry)
        elif self.clase.equipo == "CARGA" and doc.nombre[4:6] != "BL":
            self.error("En los modelos de carga PSSE pide que los caracteres 5 y 6 del nombre sean BL. Por ejemplo, %sBL" % (doc.nombre + "XXXX")[:4])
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
                    self.valor[f.nombre] = float(f.valor) if clase == "CON" else valor_icon(f.valor)
                    if not self._es_texto(f.nombre):
                        real(self.valor[f.nombre])
                except (ValueError, OverflowError):
                    self.error("%s %s: valor no válido «%s»" % (clase, f.nombre, f.valor))
        for k in self.q.propios:          # los datos del equipo se usan como un ICON más
            if "EQ_" + k in self.lugar:
                self.error("«EQ_%s» no se puede usar en la planilla: es un dato del equipo" % k)
            self.lugar["EQ_" + k] = ("ICON", self.d.guarda[k])
            self.valor["EQ_" + k] = int(self.sitio[k]) if CAMPOS[k].clase == "barra" else str(self.sitio[k])
        self._mal_planilla = len(self.mensajes) > antes

    def _es_texto(self, nombre):
        return isinstance(self.valor.get(nombre), str)

    def _dato(self, nombre):
        """(clase, cómo se lee) de una fila de la planilla. La clase de un ICON de texto es TEXTO."""
        clase, n = self.lugar[nombre]
        if isinstance(n, str):             # dato del equipo: n ya es cómo se lee
            return "TEXTO" if self._es_texto(nombre) else "ICON", n
        return ("CON", self.d.con(n)) if clase == "CON" else ("TEXTO", self.d.lee("CHRICN", pos("M", n))) if self._es_texto(nombre) else ("ICON", self.d.icon(n))

    def _constante(self, c):
        """Lo que da una constante que es un ICON o un texto y nada más; None si es una cuenta."""
        v = c.params["VALOR"].strip()
        if texto_de(v) is not None:
            return "TEXTO", cadena(valor_icon(v))
        t = c.params["TIPO"]
        if t == "ENTERO" and not (v.upper() in self.lugar and self.lugar[v.upper()][0] == "ICON"):
            n = None if nombres_en(v) else self._cuenta(v)
            if n is not None and n != int(n):
                raise ErrorExpresion("«%s» no es un entero" % v)
            return "ICON", "%d" % n if n is not None else "NINT(%s)" % traducir(v, self._acceso)
        if t == "REAL" and not (v.upper() in self.lugar and self._es_texto(v.upper())):
            return None
        x = self._dato(v.upper()) if v.upper() in self.lugar else ("CON",)
        return x if x[0] != "CON" else None

    def _acceso(self, nombre):
        if nombre not in self.lugar:
            raise ErrorExpresion("«%s» no está en la planilla de CON e ICON" % nombre)
        if self._es_texto(nombre):
            raise ErrorExpresion("«%s» es un texto y acá va un número" % nombre)
        clase, x = self._dato(nombre)
        return x if clase == "CON" else "REAL(%s)" % x

    def _parametros(self):
        self.p, usados = {}, set()
        self.propio = {}
        for c in self.doc.componentes.values():
            q = self.p[c.id] = {}
            if c.tipo == "FORTRAN":
                usados |= self._propio(c)
            elif c.tipo == "TIMER" and c.params["TIPO"] in TIMERS:
                self._timer(c)
            elif c.tipo == "MENSAJE" and c.params["CUANDO"] in mensaje._CUANDO:
                usados |= self._mensaje(c)
            for p in c.bloque.parametros:
                v = str(c.params.get(p.nombre, ""))
                if p.clase == "opcion" and v not in p.opciones:
                    self.error("%s: %s no admite «%s»" % (c.id, p.nombre, v), c.id)
                elif p.clase == "expresion" and not (p.nombre in ("VMAX", "VMIN") and c.bloque.limitable and not c.limitado):
                    usados |= nombres_en(v)
                    try:
                        if c.tipo == "CONSTANTE" and (self._constante(c) or ("",))[0] == "TEXTO":
                            continue
                        q[p.nombre] = traducir(v, self._acceso)
                    except ValueError as e:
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
                    elif self._es_texto(v):
                        self.error("%s: «%s» es un texto y acá va un número" % (c.id, v), c.id)
                    else:
                        q[p.nombre] = self._dato(v)[1]
            if c.tipo == "TIMER" and c.id in self.propio:
                self.propio[c.id].datos.append(("PT", "CON", q.get("PT")))
                if (self._numero(c, "PT") or 0.0) < 0:
                    self.error("%s: PT no puede ser negativo" % c.id, c.id)
            if c.tipo == "RAMA":
                usados.add(c.params["CIRCUITO"].strip().upper())
            if c.tipo == "SUMADOR" and (not c.params["SIGNOS"] or set(c.params["SIGNOS"]) - set("+-")
                                        or len(c.params["SIGNOS"]) > 8):
                self.error("%s: los signos son + o -, de 1 a 8" % c.id, c.id)
            if c.tipo == "ETIQUETA" and not c.params["NOMBRE"].strip():
                self.error("%s: falta el nombre de la etiqueta" % c.id, c.id)
            if c.tipo in ("MAXIMO", "MINIMO") and c.params["ENTRADAS"].strip() not in list("2345678"):
                self.error("%s: la cantidad de entradas va de 2 a 8" % c.id, c.id)
        for n in self.lugar:
            if n not in usados and n not in ["EQ_" + k for k in self.q.propios]:
                self.aviso("%s %s no se usa en el diagrama" % (self.lugar[n][0], n))

    def _mensaje(self, c, tipo=None):
        """La primera vez, con todas las entradas como reales; con la red armada, con el tipo de cada una."""
        clases = dict({n: "CON" for n in P.lista(c.params["ENTRADAS"]) + ["ACTIVA", "TIEMPO", "DT"]}, BARRA="ICON", MAQUINA="TEXTO")
        clases.update(tipo or {})
        antes = self.propio.get(c.id)

        def clase(n):
            if n not in clases:
                x = P.valor(getattr(c, "mapa", None), n, lambda k: self._dato(k) if k in self.lugar else None, self._acceso)
                if not x:
                    raise ErrorExpresion("«%s» no es una entrada del bloque ni está en la planilla" % n)
                return x[0]
            return clases[n]
        try:
            t = mensaje.texto(P._ascii(c.params["FORMATO"]), clase)
        except ErrorExpresion as e:
            self.error("%s: %s" % (c.id, e), c.id)
            return set()
        if antes:                          # los datos no cambian
            self.propio[c.id] = P.Propio(mensaje.como_fortran(c, t), lambda n: None, self.modo == "rele")
            self.propio[c.id].datos = antes.datos
            return set()
        return self._propio(mensaje.como_fortran(c, t))

    def _timer(self, c, lentas=()):
        f = P.Propio(timer.como_fortran(c, TIMERS[c.params["TIPO"]], lentas), lambda n: None, self.modo == "rele")
        f.tipo = {"SET": "ENTRA", "RESET": "ENTRA"}
        f.datos = getattr(self.propio.get(c.id), "datos", [])
        self.propio[c.id] = f

    def _propio(self, c):
        def planilla(n):
            return self._dato(n) if n in self.lugar else None
        mapa, malos = getattr(c, "mapa", None), []

        def dato(n):
            try:
                return P.valor(mapa, n, planilla, self._acceso)
            except ErrorExpresion as e:
                malos.append("%s %s" % (n, e))
        f = self.propio[c.id] = P.Propio(c, dato, self.modo == "rele")
        for t in f.errores + malos:
            self.error("%s: %s" % (c.id, t), c.id)
        for t in f.avisos:
            self.aviso("%s: %s" % (c.id, t), c.id)
        return {x for n, _, _ in f.datos for x in ({n} if mapa is None else nombres_en(mapa[n]))}

    def _numero(self, c, nombre):
        return self._cuenta(c.params[nombre])

    def _cuenta(self, texto):
        """Valor de una expresión con los datos de la planilla, o None."""
        try:
            t = traducir(texto, lambda n: "(%r)" % float(self.valor[n]))
            return float(eval(t, {"__builtins__": {}}))
        except (ValueError, KeyError, ArithmeticError, SyntaxError, TypeError):
            return None

    def _tiempo_nulo(self, id):
        return self._numero(self.doc.componentes[id], "T") == 0.0

    def _red(self):
        doc = self.doc
        redes = Redes(doc)
        if self.arriba is None:
            self.mensajes += redes.mensajes()
        else:                              # primero lo que se ve en el diagrama; de adentro de los bloques, sólo lo que agrega algo
            ya = {m.id for m in self.arriba}
            self.mensajes += self.arriba + [m for m in redes.mensajes() if self.origen[m.id] not in ya | {m.id}]
        self.activos = [c for c in doc.componentes.values() if c.tipo not in PASIVOS]
        self._directos(redes)
        if self.fallo:
            return
        self.ent, self.sal, self.sals, self.previos = {}, {}, {}, {}
        activos = {c.id for c in self.activos}
        self.enteros = {r for r, t in tipos_de_red(doc, redes).items() if t == "ENTERO"}      # cables con una variable INTEGER
        for c in self.activos:
            ps = c.bloque.puertos(c.params)
            self.ent[c.id] = [redes.red_de[(c.id, p.nombre)] for p in ps if p.sentido == "E"]
            s = self.sals[c.id] = [redes.red_de[(c.id, p.nombre)] for p in ps if p.sentido == "S"]
            self.sal[c.id] = s[0] if s else None
            f = self.propio.get(c.id)      # del código del usuario cuentan sólo las entradas que usa el cálculo
            hacen_falta = [r for r, n in zip(self.ent[c.id], f.ent) if n in f.usa["CALCULO"]] if f else self.ent[c.id]
            self.previos[c.id] = [e[0] for e in (redes.emisor.get(r) for r in hacen_falta) if e and e[0] in activos]
        self._lazos_de_timer(redes)
        self.nombre_red = {r: "V_" + e[0] + ("" if e[1] == "S" else "__" + e[1]) for r, e in redes.emisor.items() if e and r not in self.callados}
        self.numero_red = {}
        for c in self.activos:
            for r in self.sals[c.id]:
                if r not in self.numero_red and r not in self.enteros:
                    self.numero_red[r] = len(self.numero_red) + 1
                    t = self.nombre_red[r][2:].replace("__", ".") if r in self.nombre_red else c.id
                    self.senales.append(("%s (%s)" % (t, c.params["SENAL"]) if c.tipo == "ENTRADA" else t, c.id))
        self.final = [self.numero_red.get(self.ent[c.id][0], 0) for c in self.activos if c.tipo == "SALIDA"]
        self._revisa_senales()
        for c in self.activos:
            if c.tipo in ("A_ENTERO", "A_REAL") and (self.ent[c.id][0] in self.enteros) == (c.tipo == "A_ENTERO"):
                self.aviso("%s: lo que le llega ya es %s" % (c.id, "un entero" if c.tipo == "A_ENTERO" else "un real"), c.id)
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
        for id, f in self.propio.items():
            if self.doc.componentes[id].tipo == "TIMER":
                continue
            pide = {e for e in f.ent if f.tipo.get(e) == "ENTERO"}
            for e, r in zip(f.ent, self.ent[id]):
                f.tipo[e] = self.directo[r][0] if r in self.directo else "ENTERO" if r in self.enteros else "REAL"
                if e in pide and f.tipo[e] not in ("ENTERO", "ICON"):
                    self.error("%s: la entrada %s es entera y le llega un %s: usar el bloque «Real a entero»" % (id, e, f.tipo[e].lower()), id)
            if self.doc.componentes[id].tipo == "MENSAJE":
                tipo = f.tipo
                self._mensaje(self.doc.componentes[id], {e: {"ENTERO": "ICON", "REAL": "CON"}.get(t, t) for e, t in tipo.items()})
                f = self.propio[id]
                f.tipo = tipo
            for t in f.llamadas():
                self.error("%s: %s" % (id, t), id)
        self.l = {v: i + len(self.reserva) for i, v in enumerate(doc.orden_var)}
        self.nv = len(doc.orden_var) + len(self.reserva)
        ni, nc = len(doc.icon) + len(self.q.guarda), len(doc.con)
        self.icon_rama = ni if any(f.rama for f in self.propio.values()) else None
        ni += 0 if self.icon_rama is None else 3
        self.ni, self.nc, self.nvt = ni, nc, self.nv
        if self.prueba is not None:        # lugares que agrega la versión de ensayo, al final de cada arreglo
            self.x = {"senal": self.d.icon(ni), "solo": self.d.icon(ni + 1), "forma": self.d.icon(ni + 2),
                      "amp": self.d.con(nc), "par": self.d.con(nc + 1)}
            self.base = {c.id: self.nv + len(self.senales) + i for i, c in enumerate(
                q for q in self.activos if q.tipo in FUENTES or q.tipo == "SALIDA" and (
                    SALIDAS[q.params["SENAL"]].pone == "S_" or q.params["SENAL"] == "ECOMP"))}
            self.ni, self.nc, self.nvt = ni + 3, nc + 2, self.nv + len(self.senales) + len(self.base)

    def _lazos_de_timer(self, redes):
        """Una entrada de un temporizador que vuelve de su propia salida actúa recién al final del paso."""
        for c in self.activos:
            if c.tipo != "TIMER":
                continue
            lentas = []
            for n in ("RESET", "SET"):
                e = redes.emisor.get(redes.red_de[(c.id, n)])
                previos = {i: [] if i != c.id and self.doc.componentes[i].bloque.corta and not self._tiempo_nulo(i) else p for i, p in self.previos.items()}
                if e and lazo(c.id, dict(previos, **{c.id: [e[0]]})):
                    lentas.append(n)
            if lentas:
                self._timer(c, lentas)
                self.previos[c.id] = [e[0] for e in (redes.emisor.get(redes.red_de[(c.id, n)]) for n in ("SET", "RESET") if n not in lentas) if e]

    def _directos(self, redes):
        """Un ICON que llega por cable a un bloque de Fortran entra como es, entero o texto, y no como REAL."""
        self.directo, self.callados, fuera = {}, set(), set()      # red -> (clase, texto que lo lee); redes sin variable REAL
        for k, r in redes.red_de.items():
            if (self.doc.componentes[k[0]].tipo, k[1]) in OPCIONALES and not redes.emisor.get(r):
                self.directo[r] = "CERO", "0.0"
                self.callados.add(r)
        for c in self.activos:
            x = self._constante(c) if c.tipo == "CONSTANTE" else None
            if x is None:
                continue
            red = redes.red_de[(c.id, "S")]
            usan = [self.doc.componentes[k[0]] for k, r in redes.red_de.items() if r == red and k[0] != c.id]
            otros = [u.id for u in usan if u.tipo not in PASIVOS + ("FORTRAN", "MENSAJE")]
            otros += [u.id for u in usan if u.tipo == "MENSAJE" and redes.red_de[(u.id, "ACTIVA")] == red and x[0] == "TEXTO"]
            self.directo[red] = x
            if x[0] == "TEXTO" and otros:
                self.error("%s es un texto: sólo puede entrar a un bloque de Fortran o de mensaje, no a %s" % (c.id, ", ".join(otros)), otros[0])
            if x[0] == "TEXTO" or usan and not otros:
                self.callados.add(red)
                fuera.add(c.id)
        self.activos = [c for c in self.activos if c.id not in fuera]

    def _revisa_senales(self):
        """Que las señales existan en el equipo del modelo y que estén las salidas que hacen falta."""
        clase, salidas, vistas = self.clase, [c for c in self.activos if c.tipo == "SALIDA"], {}
        for c in self.activos:
            s = c.params.get("SENAL")
            if c.tipo == "ENTRADA" and s in ENTRADAS and clase.equipo not in ENTRADAS[s].equipos:
                self.error("%s: un modelo de la clase «%s» no tiene la señal %s" % (c.id, clase.descripcion, s), c.id)
        for c in salidas:
            s = c.params["SENAL"]
            if s in vistas:
                self.error("%s: la señal %s ya la escribe %s" % (c.id, s, vistas[s]), c.id)
            vistas[s] = c.id
            if s not in SALIDAS or s in clase.salidas:
                continue
            if clase.equipo in SALIDAS[s].equipos and self.modo == "control" and SALIDAS[s].pone != "S_":
                self.aviso("%s: %s no es la salida habitual de esta clase de modelo" % (c.id, s), c.id)
            else:
                self.error("%s: un modelo de la clase «%s» no escribe %s%s" % (
                    c.id, clase.descripcion, s, "; escribe " + ", ".join(clase.salidas) if clase.salidas else ""), c.id)
        self.hay = {x for x in vistas if x in SALIDAS}
        if self.modo == "inyecta":
            juegos = JUEGOS[clase.equipo]
            inyecta = {s for s in vistas if s in SALIDAS and SALIDAS[s].pone == "S_"}
            if not self.fallo and not any(all(len(set(a) & inyecta) == 1 for a in j) and inyecta <= {x for a in j for x in a} for j in juegos):
                self.error("Faltan o sobran salidas a la red. Hace falta: " + "; o bien ".join(
                    " y ".join(" o ".join(a) for a in j) for j in juegos))
        elif self.modo == "control" and not salidas and not any("PASO" in f.tiene and self.doc.componentes[i].tipo == "FORTRAN" for i, f in self.propio.items()):
            self.error("El modelo no tiene ninguna salida a PSSE")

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

    def _calculo(self, modo, pasos=True):
        r = []
        for accion, id in self.pasos:
            c = self.doc.componentes[id]
            p = self.p[id]
            e = [self._lee(x) for x in self.ent[id]]
            v = self.nombre_red.get(self.sal[id]) if self.sal[id] is not None else None
            if accion == "salida":
                x = self.d.lee("STATE", self._ks(id)[0])
                r.append("%s = %s" % (v, B.acotar(x, p) if c.limitado else x))
            elif c.bloque.funcion:
                r.append("%s = %s" % ("AUX" if accion == "estado" else v, B.funcion(c, p, modo, e[0], self._ks(id))))
            elif c.tipo in FUENTES + ("CONSTANTE", "REFERENCIA"):
                r.append("%s = %s" % (v, self._fuente_senal(c)))
                if self.prueba is not None and c.tipo in FUENTES:
                    r.append("IF (%s /= 0) %s = %s" % (self.x["solo"], v, self.d.lee("VAR", pos("L", self.base[id]))))
            elif c.tipo in ("SALIDA", "SCOPE"):
                if c.params.get("SENAL") == "ECOMP":                       # antes de MODE 2 PSSE repone ECOMP = ETERM: se escribe siempre
                    r += self._escribe(c, e[0])
                    if self.prueba is not None:
                        r += ["IF (%s /= 0) %s" % (self.x["solo"], x) for x in self._escribe(c, self.d.lee("VAR", pos("L", self.base[id])))]
                elif modo == 3 and id in getattr(self, "base", {}):        # lo que se inyecta tiene que tener un valor siempre
                    r += ["S_%s = %s" % (c.params["SENAL"], e[0]), "IF (%s /= 0) S_%s = %s" % (
                        self.x["solo"], c.params["SENAL"], self.d.lee("VAR", pos("L", self.base[id])))]
                elif modo == 3:
                    r += [("IF (%s == 0) " % self.x["solo"] if self.prueba is not None and c.tipo == "SALIDA" else "") + x
                          for x in self._escribe(c, e[0])]
            elif c.tipo in ("FORTRAN", "TIMER", "MENSAJE"):
                if self.sals[id]:
                    r.append(self.propio[id].llamada(2, *self._argumentos(id)))
            else:
                r.append("%s = %s" % (v, B.directo(c, p, e)))
            if self.prueba is not None and accion != "estado":
                r += ["CALL PRUEBA(%d, %s)" % (self.numero_red[x], self.nombre_red[x]) for x in self.sals[id] if x in self.numero_red]
        if modo in (2, 3) and pasos:
            for id, f in self.propio.items():
                if "PASO" in f.tiene and (f.donde == "MODE2") == (modo == 2):      # MODE 3 se llama varias veces por paso
                    u, t = pos("L", self.l[id + ".ULTIMO"]), self.d.escalar("TIME")
                    r += ["IF (%s > %s) THEN" % (t, self.d.lee("VAR", u)), "   " + self.d.pone("VAR", u, t),
                          "   " + f.llamada(3, *self._argumentos(id)), "END IF"]
        return r

    def _lee(self, red):
        """El cable en una cuenta: los bloques de cálculo trabajan con reales."""
        n = self.nombre_red.get(red)
        return "REAL(%s)" % n if red in self.enteros and n else n

    def _argumentos(self, id):
        vuelve = "(%s)" if self.doc.componentes[id].tipo == "TIMER" else "%s"        # Q -> RESET: entra una copia
        return [self.directo[x][1] if x in self.directo else (vuelve if x in self.sals[id] else "%s") % (self._lee(x) if self.doc.componentes[id].tipo == "TIMER" else self.nombre_red[x]) for x in self.ent[id]], [self.nombre_red[x] for x in self.sals[id]]

    def _fuente_senal(self, c):
        if c.tipo == "ENTRADA":
            return self.d.senal(ENTRADAS[c.params["SENAL"]].lee)
        if c.tipo == "BARRA":
            return "EN_BARRA(%d, %s)" % (R.MAGNITUD_BARRA[c.params["MAGNITUD"]], self.p[c.id]["NUMERO"])
        if c.tipo == "RAMA":
            ck = c.params["CIRCUITO"].strip().upper()
            x = self._dato(ck) if ck in self.lugar else ("",)
            ck = "CIRCUITO(%s)" % x[1] if x[0] == "ICON" else x[1] if x[0] == "TEXTO" else cadena(texto_de(ck) or ck)
            return "FLUJO(%d, %s, %s, %s)" % (R.MAGNITUD_RAMA[c.params["MAGNITUD"]], self.p[c.id]["DESDE"], self.p[c.id]["HASTA"], ck)
        if c.tipo == "CONSTANTE":
            x = self._constante(c)
            return x[1] if x else self.p[c.id]["VALOR"]
        return self.d.lee("VAR", pos("L", self.l[c.id]))

    def _escribe(self, c, x):
        """Líneas que escriben la salida de PSSE o la VAR."""
        if c.tipo != "SALIDA":
            return [self.d.pone("VAR", pos("L", self.l[c.id]), x)]
        s = c.params["SENAL"]
        p = SALIDAS[s].pone
        if p == "S_":
            return ["S_%s = %s" % (s, x)]
        if p.startswith("CALL"):           # PSSE toma la señal auxiliar de la primera VAR
            return [self.d.pone("VAR", "L", x), p % x]
        return [self.d.senal("{=" + p[1:-1].partition(":")[0] + ":" + x + (":" + p[1:-1].partition(":")[2] if ":" in p else "") + "}")]

    def _conocida(self, c):
        """La salida arranca con un valor que ya calculó PSSE. Se puede cambiar en el bloque."""
        return {"PSSE": True, "DIAGRAMA": False}.get(c.params["INICIO"], SALIDAS[c.params["SENAL"]].conocida)

    def _despeja(self, c):
        """La entrada es una referencia que este modelo calcula al arrancar."""
        s = c.params.get("SENAL")
        return c.tipo == "ENTRADA" and {"MIDE": False, "DESPEJA": True}.get(
            c.params["INICIO"], self.modo != "rele" and s in self.clase.despeja)

    def _inicial(self, s):
        return self.d.senal(INICIAL_CC.get((self.clase.equipo, s)) or SALIDAS[s].lee)

    # ---- inicialización (MODE 1) -------------------------------------------------------------------------------------
    def _inicio(self):
        """Parte de lo que PSSE ya conoce (salidas EFD y PMECH, señales medidas y constantes) y despeja el resto."""
        self.r, self.sabe = [], set(self.callados)
        for c in self.activos:
            if c.tipo in B.CON_DATOS:
                self.r.append(B.control(c, self.p[c.id]))
                self._revisa(c)
        pendientes, fin = [], []
        for c in self.activos:
            if c.tipo == "SALIDA" and self._conocida(c):
                self._define(self.ent[c.id][0], self._inicial(c.params["SENAL"]))
                if "{" not in SALIDAS[c.params["SENAL"]].lee and SALIDAS[c.params["SENAL"]].pone != "S_":         # el valor no viene de PSSE: hay que dárselo a los demás modelos
                    fin.append(c)
            elif c.tipo in ("SALIDA", "SCOPE"):
                fin.append(c)
            elif c.tipo == "REFERENCIA" or self._despeja(c):
                fin.append(c)
            else:
                pendientes.append(c)
        while pendientes:
            antes = len(pendientes)
            pendientes = [c for c in pendientes if not self._paso(c)]
            if len(pendientes) == antes and not self._supone(pendientes):
                break
        faltan = {x for c in self.activos for x in self.ent[c.id] + self.sals[c.id] if x not in self.sabe}
        if pendientes or faltan:
            ids = [c.id for c in pendientes] or [self.nombre_red[x][2:] for x in sorted(faltan)]
            self.error("No se puede calcular el valor inicial de: %s. Falta una referencia que se despeje, o sobra una"
                       % ", ".join(ids), ids[0])
        if self.fallo:
            return []
        for c in fin:
            if c.tipo in ("SALIDA", "SCOPE"):
                self.r += self._escribe(c, self._lee(self.ent[c.id][0]))
            elif c.tipo == "REFERENCIA":
                self.r.append(self.d.pone("VAR", pos("L", self.l[c.id]), self.nombre_red[self.sal[c.id]]))
            else:
                x = ENTRADAS[c.params["SENAL"]].lee
                self.r.append(self.d.senal("{=" + x[1:-1].partition(":")[0] + ":" + self.nombre_red[self.sal[c.id]] + (
                    ":" + x[1:-1].partition(":")[2] if ":" in x else "") + "}"))
        for id, f in self.propio.items():
            if "PASO" in f.tiene:
                self.r.append(self.d.pone("VAR", pos("L", self.l[id + ".ULTIMO"]), self.d.escalar("TIME")))
        if self.prueba is not None:
            for x, n in self.numero_red.items():
                self.r.append(self.d.pone("VAR", pos("L", self.nv + n - 1), self.nombre_red[x]))
            for id, n in self.base.items():
                self.r.append(self.d.pone("VAR", pos("L", n), self._lee(self.ent[id][0] if self.sal[id] is None else self.sal[id])))
        return self.r

    def _define(self, red, expr, entero=False):
        self.r.append("%s = %s" % (self.nombre_red[red], "NINT(%s)" % expr if red in self.enteros and not entero else expr))
        self.sabe.add(red)

    def _sobra(self, c):
        self.aviso("%s: la condición inicial queda sobredeterminada; el modelo puede arrancar fuera de régimen" % c.id, c.id)

    def _paso(self, c):
        """Intenta resolver un bloque. True si ya no queda nada por hacer con él."""
        p, ent, sal = self.p[c.id], self.ent[c.id], self.sal[c.id]
        v = self.nombre_red.get(sal)
        e = [self._lee(x) for x in ent]
        falta = [i for i, x in enumerate(ent) if x not in self.sabe]
        listo = sal in self.sabe
        if c.tipo in FUENTES + ("CONSTANTE",):
            if listo:
                self._sobra(c)
            else:
                self._define(sal, self._fuente_senal(c), c.tipo == "CONSTANTE")
            return True
        if c.tipo in ("FORTRAN", "TIMER", "MENSAJE"):
            return self._paso_propio(c, ent)
        if not c.bloque.funcion:
            if not falta and not listo:
                self._define(sal, B.directo(c, p, e), c.tipo == "A_ENTERO")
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

    def _paso_propio(self, c, ent):
        f, a = self.propio[c.id], self._argumentos(c.id)
        faltan = {n for n, x in zip(f.ent, ent) if x not in self.sabe}
        sabe_sal = [x in self.sabe for x in self.sals[c.id]]
        if faltan and sabe_sal and all(sabe_sal) and faltan <= f.usa["INVERSA"]:
            self.r.append(f.llamada(4, *a))
            self.sabe |= set(ent)
        elif faltan & (f.usa["INICIO"] | (f.usa["CALCULO"] if f.sal else set())):
            return False
        elif any(sabe_sal) and c.tipo != "TIMER":
            self._sobra(c)
        if "INICIO" in f.tiene:
            self.r.append(f.llamada(1, *a))
        if f.sal and not any(sabe_sal):
            self.r.append(f.llamada(2, *a))
            self.sabe |= set(self.sals[c.id])
        return True

    def _paso_washout(self, c, p, e, falta, ks):
        self._cero = getattr(self, "_cero", set()) | {c.id}
        if falta:
            return False
        self.r.append("AUX = " + B.funcion(c, p, 1, e[0], ks))
        self._revisa(c)
        return True

    def _estado(self, c, destino, v, ks):
        self.r.append("%s = %s" % (destino, B.funcion(c, self.p[c.id], 1, v, ks)))
        if c.tipo == "INTEGRADOR":
            self.r.append("IF (%s == 0.0) IERR = 4" % self.p[c.id]["T"])
        self._revisa(c)

    def _revisa(self, c):
        self.r.append("CALL REVISA(IERR, %s)" % cadena(c.id))

    def _supone(self, pendientes):
        """Sin avance: un integrador con límites descansa en el límite hacia donde lo lleva su entrada; si tampoco se conoce la
        entrada, en régimen vale cero."""
        for c in pendientes:                       # un temporizador arranca con la salida en cero (TOF, según SET), aunque no se sepa el RESET
            if c.tipo == "TIMER" and not self.sabe & set(self.sals[c.id]):
                s, tof = self.ent[c.id][0], c.params["TIPO"] == "TOF"
                if not tof or s in self.sabe:
                    self._define(self.sals[c.id][0], "MERGE(1.0, 0.0, %s > 0.5)" % (self.directo[s][1] if s in self.directo else self._lee(s)) if tof else "0.0")
                    self._define(self.sals[c.id][1], "0.0")
                    return True
        for c in pendientes:
            if c.tipo in B.INTEGRAN and c.limitado and self.ent[c.id][0] in self.sabe:
                p, u = self.p[c.id], self._lee(self.ent[c.id][0])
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
        des = {n: t for n, t, _ in d.variables()}
        var = list(self.reserva) + [(v, des[v] or v) for v in d.orden_var]
        con, icon = [(f.nombre, _une(f.descripcion, f.unidad)) for f in d.con], [(f.nombre, f.descripcion) for f in d.icon]
        icon += [("EQ_" + k, "Equipo propio: " + CAMPOS[k].titulo) for k in self.q.guarda]
        if self.icon_rama is not None:
            icon += [("RAMA%d" % n, "Lugar de trabajo para abrir ramas") for n in (1, 2, 3)]
        if self.prueba is not None:
            icon += [("P_SENAL", "Ensayo: señal perturbada"), ("P_SOLO", "Ensayo: 1, entradas congeladas"), ("P_FORMA", "Ensayo: forma")]
            con += [("P_AMP", "Ensayo: amplitud"), ("P_PAR", "Ensayo: duración o frecuencia")]
            var += [("P_%d" % n, "Ensayo: " + t) for n, (t, _) in enumerate(self.senales, 1)]
            var += [("P_%s" % i, "Ensayo: valor inicial de " + i) for i in self.base]
        return [("CON", "J", con), ("ICON", "M", icon),
                ("STATE", "K", [(i, t) for i, _, t in d.estados()]),
                ("VAR", "L", var)]

    @property
    def _tentry(self):
        return "T" + self.doc.nombre[1:]             # PSSE cambia la primera letra

    @property
    def _argumentos_sub(self):
        return ", ".join((self.q.var,) + self.q.args)

    def _indices(self):
        x, d = self.q.indices, self.d
        r = ["   %s = %s" % (n, d.senal(x[k]) if isinstance(x, tuple) else d.lee(x, "%d, ISLOT" % (k + 1))) for k, n in enumerate("JKLM")]
        if any("BSSQNC" in t for t in self.q.barra(d.version)):
            r.append("   IB = 0")
        return r + ["   " + d.senal(t) for t in self.q.barra(d.version)] + [""]

    def _declara(self, entero=True):
        d, q = self.d, self.q
        s = ["   " + x if x else "" for x in d.inicio] + ["", "   INTEGER %s, J, K, L, M, IB, IERR, N" % ", ".join((self._argumentos_sub,) + q.enteros)]
        s += ["   INTEGER MODE"] * d.nuevo + ["   REAL AUX"] + ["   CHARACTER(LEN=12) EQ"] * bool(q.previo)
        ns = sorted(self.nombre_red[r] for r in self.enteros if r in self.nombre_red)
        s += ["   INTEGER " + ", ".join(ns[i:i + 5]) for i in range(0, len(ns), 5)]
        vs = sorted(set(self.nombre_red.values()) - set(ns)) + sorted("S_" + x for x in self.hay if SALIDAS[x].pone == "S_")
        s += ["   REAL " + ", ".join(vs[i:i + 5]) for i in range(0, len(vs), 5)]
        return s + [""] + ["   MODE = GET_MODE()"] * d.nuevo

    def _fuera(self):
        return self.d.senal(self.q.fuera(self.d.version))

    def _fuente_tentry(self):
        """Los relés corren acá, una vez por paso, con la red convergida. Los que inyectan, en cada iteración de la red."""
        iny = self.modo == "inyecta"
        s = ["", "SUBROUTINE %s(%s)" % (self._tentry, self._argumentos_sub), "   ! T-ENTRY: PSSE lo llama %s" % (
            "en cada iteracion de la red, para sumar la corriente" if iny else "apenas resuelta la red (IT=2)"), ""]
        s += self._declara() + ["   IF (MODE /= 1 .AND. MODE /= 3) RETURN" if iny else
                                "   IF (MODE /= 3 .OR. .NOT. %s) RETURN" % self.d.escalar("IFLAG")] + self._indices()
        if self._fuera():
            s += ["   IF (%s) RETURN" % self._fuera(), ""]
        if not iny:
            return s + ["   " + x for x in self._calculo(3)] + [""] + self._subprogramas(False) + ["END SUBROUTINE %s" % self._tentry]
        s.append("   IF (MODE == 1) THEN      ! antes de las condiciones iniciales del modelo")
        if self.clase.equipo in ("FACTS", "DC2", "VSC", "MTDC"):      # de los demás, PSSE ya tiene la corriente inicial
            s += ["      S_%s = %s" % (x, self._inicial(x)) for x in sorted(self.hay) if SALIDAS[x].pone == "S_"] + ["      CALL INYECTA"]
        s += ["      RETURN", "   END IF"] + ["   " + x for x in self._calculo(3, False)] + ["   CALL INYECTA", ""] + self._subprogramas(False)
        return s + ["END SUBROUTINE %s" % self._tentry]

    def _fuente(self, inicio):
        d, doc = self.d, self.doc
        nc, ni = self.nc, self.ni
        s = ["!" + "-" * 78, "! %s - %s" % (doc.nombre, ascii_(doc.descripcion) or ascii_(CLASES[doc.clase].descripcion)),
             "! Generado por el editor de modelos para PSSE %d. Los cambios se hacen en el diagrama." % d.version, "!",
             "! %s IC=%d IT=%d  NICON=%d NCON=%d NSTATE=%d NVAR=%d" % (
                 self.q.registro(d.version).split("'USR")[1].split("'")[0].join(("USR", "")), doc.ic, doc.it, ni, nc, self.ns, self.nvt)]
        for clase, letra, filas in self._filas():
            for n, (nom, des) in enumerate(filas):
                s.append(("!   %-12s %-14s %s" % ("%s(%s)" % (clase, pos(letra, n)), nom, ascii_(des))).rstrip())
        s.append("!" + "-" * 78)
        if d.nuevo and (self.propio or self._usa_api()):
            s.append("!DEC$ OBJCOMMENT LIB:\"psseng.lib\"")
        s += ["SUBROUTINE %s(%s)" % (doc.nombre, self._argumentos_sub), ""]
        c = s.append
        s += self._declara()
        c("   IF (MODE == 8) THEN")
        for clase, _, filas in self._filas():
            if clase in d.describe:
                for n, (nom, des) in enumerate(filas):
                    t = cadena("%s: %s" % (nom, des) if des and des != nom else nom)
                    c("      " + d.pone(clase + "_DSCRPT", str(n + 1), t))
        c("      RETURN")
        c("   END IF")
        c("")
        s += self._indices()
        c("   IF (MODE <= 4) THEN")
        if self._fuera():
            c("      IF (%s) %s" % (self._fuera(), "THEN" if self.modo == "inyecta" and self.clase.equipo in R.ARRANQUE else "RETURN"))
            if self.modo == "inyecta" and self.clase.equipo in R.ARRANQUE:
                if self.clase.equipo != "IND":
                    s += ["         " + d.pone(x, "MC", "(0.0, 0.0)" if x == "ISORCE" else "0.0") for x in ("ISORCE", "PELEC", "QELEC", "ETERM", "ECOMP")]
                s += ["         RETURN", "      END IF"]
        c("      IF (%s) THEN" % d.escalar("MIDTRM"))
        c("         CALL NOTMID")
        c("         RETURN")
        c("      END IF")
        c("   END IF")
        c("")
        c("   SELECT CASE (MODE)")
        fin = ["CALL INYECTA"] if self.modo == "inyecta" and self.clase.equipo in ("MAQ", "EOL") else []      # la fuente se escribe también acá
        if self.modo == "inyecta" and self.clase.equipo in R.ARRANQUE:
            inicio = ["CALL ARRANCA"] + inicio
        for modo, titulo, cuerpo in ((1, "condiciones iniciales", inicio), (2, "derivadas", self._calculo(2)),
                                     (3, "salidas: van en el T-ENTRY, %s" % self._tentry if self.modo == "rele" else "salidas",
                                      ["RETURN"] if self.modo == "rele" else self._calculo(3) + fin)):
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
        s += self._subprogramas()
        c("END SUBROUTINE %s" % doc.nombre)
        if self.modo in ("rele", "inyecta"):
            s += self._fuente_tentry()
        return "\n".join(y for x in s for y in _parte(x)) + "\n"

    def _informe(self, formato, *lista):
        return ["WRITE(DBUF01, %s) %s" % (formato, ", ".join(lista)) if lista else "WRITE(DBUF01, %s)" % formato,
                "CALL REPORTS(%s, DBUF01, 1)" % self.d.escalar("IPRT")]

    def _docu(self):
        def rango(letra, n):
            return "%s, %s" % (letra, pos(letra, n - 1)) if n else "0, 0"
        doc = self.doc
        r = ["CALL docuHeading", "CALL SHOW_MODEL_INDICIES(%s, %s, %s, %s, 0, 0)" % (
            rango("M", self.ni), rango("J", self.nc), rango("K", self.ns), rango("L", self.nvt))]
        for n, f in enumerate(doc.icon):
            if self._es_texto(f.nombre):
                r += self._informe("'(3X,A,T24,A12)'", cadena(f.nombre), "ADJUSTR(%s)" % self._dato(f.nombre)[1])
            else:
                r += self._informe("'(3X,A,T24,I12)'", cadena(f.nombre), self.d.icon(n))
        for n, f in enumerate(doc.con):
            r += self._informe("'(3X,A,T24,G14.6)'", cadena(f.nombre), self.d.con(n))
        return r

    @property
    def _numeros(self):
        return "'%s' %d %d %d %d %d %d" % (self.doc.nombre, self.doc.ic, self.doc.it, self.ni, self.nc, self.ns, self.nvt)

    def _dyda(self):
        d, q = self.d, self.q
        r, formato, lista = [d.senal(t) for t in q.previo], [], []
        for i, t in enumerate(re.split(r"\{(\w+)\}", q.registro(d.version))):
            if i % 2 == 0:
                if t:
                    formato.append("A")
                    lista.append(cadena(t))
            elif t == "M":
                formato.append("A")
                lista.append(cadena(self._numeros))
            else:
                entero = CAMPOS[t].clase not in ("id", "nombre")
                x = d.senal(q.lee.get(t) or (q.numero if t == "BARRA" else q.id(d.version) if t in ("ID", "NOMBRE") else "{#%s}" % t))
                formato.append(("I7" if not i or i == 1 else "I0") if entero else "A")
                lista.append(x if entero else "TRIM(%s)" % x)
        r += self._informe("'(%s)'" % ",".join(formato), *lista)
        ni = len(self.doc.icon)
        propios = [d.guarda[k] if CAMPOS[k].clase == "barra" else "CHAR(39)//TRIM(%s)//CHAR(39)" % d.guarda[k] for k in q.guarda]
        for clase, letra, desde, n, f, por in (("ICON", "M", 0, ni, "I11", 6), (None, None, 0, 0, "", 0), ("ICON", "M", ni + len(propios), self.ni, "I11", 6),
                                               ("CON", "J", 0, self.nc, "G15.8", 5)):
            if clase is None and propios:
                r += self._informe("'(7X,%s)'" % ",".join("I11,1X" if CAMPOS[k].clase == "barra" else "A,1X" for k in q.guarda), *propios)
            elif clase == "ICON" and desde == 0 and any(self._es_texto(x.nombre) for x in self.doc.icon):
                for i in range(0, n, por):
                    fila = [self._dato(x.nombre) for x in self.doc.icon[i:i + por]]
                    r += self._informe("'(7X,%s)'" % ",".join(("A" if x[0] == "TEXTO" else "I11") + ",1X" for x in fila), *[
                        "CHAR(39)//TRIM(%s)//CHAR(39)" % x[1] if x[0] == "TEXTO" else x[1] for x in fila])
            elif clase and n > desde:
                r.append("DO N = %d, %d, %d" % (desde, n - 1, por))
                r += ["   " + x for x in self._informe(
                    "'(7X,%d(%s,1X))'" % (por, f), "(%s, IERR = N, MIN(N + %d, %d))" % (d.lee(clase, letra + "+IERR"), por - 1, n - 1))]
                r.append("END DO")
        return r + self._informe("'(7X,A)'", "'/'")

    def _usa(self, nombre):
        """Funciones de red.py que usan las señales, las salidas o los bloques de medición."""
        t = [self._fuente_senal(c) for c in self.activos if c.tipo in FUENTES] + [self._inicial(s) for s in self.hay if SALIDAS[s].lee]
        t.append(R.inyecta(self.clase.equipo, self.hay) if self.modo == "inyecta" else "")
        t.append(R.ARRANQUE.get(self.clase.equipo, "") if self.modo == "inyecta" else "")
        return any(re.search(r"\b%s\(" % nombre, x) for x in t)

    def _usa_api(self):
        return self._usa("FLUJO") or self._usa("EN_BARRA") or self._usa("DATO") or "BSSQNC" in str(self.q.barra(self.d.version))

    def _de_red(self, principal):
        """Subprogramas de INYECTA, ARRANCA y las mediciones."""
        s, q = [], self.clase.equipo
        sangra = lambda t, n: [" " * n + x if x else "" for x in t.strip("\n").split("\n")]
        if self.modo == "inyecta" and (not principal or q in ("MAQ", "EOL")):
            s += ["   SUBROUTINE INYECTA", "      ! pasa a la red lo que calculo el diagrama", "      COMPLEX :: VT, U, C, S", "      REAL :: VM, P, Q, ANG",
                  "      INTEGER :: IT"] + sangra(self.d.senal(R.inyecta(q, self.hay)), 6) + ["   END SUBROUTINE INYECTA", ""]
        if self.modo == "inyecta" and principal and q in R.ARRANQUE:
            s += ["   SUBROUTINE ARRANCA", "      COMPLEX :: VT, C, S, Y", "      REAL :: XC"] + sangra(self.d.senal(R.ARRANQUE[q]), 6) + [
                "   END SUBROUTINE ARRANCA", ""]
        for n, t in R.FUNCIONES.items():
            if self._usa(n):
                if n == "ESTATICA" and not self.d.nuevo:
                    t = t.replace("   REAL :: VM, T\n", "   REAL :: VM, T\n   REAL, EXTERNAL :: CNSTPQ, CNSTCR\n")
                s += sangra(self.d.senal(t), 3) + [""]
        return s

    def _subprogramas(self, principal=True):
        """Todo lo que va después de CONTAINS."""
        s, d = self._revisa_sub(principal), self.d
        quien = d.senal(self.q.numero), d.senal(self.q.id(d.version)) or "' '"
        s += ([""] if s and s[-1] else []) + self._de_red(principal)
        if self.propio:
            avisa, maniobras = P.rutinas(d, None if self.prueba is None else self.x["solo"], None if self.icon_rama is None else (
                lambda n: pos("M", self.icon_rama + n)), self.doc.nombre, quien)
            s += avisa.strip("\n").split("\n") + [""]
            if any({"TXT_REAL", "TXT_ENTERO"} & u for f in self.propio.values() for u in f.usa.values()):
                s += mensaje.RUTINAS.strip("\n").split("\n") + [""]
            if any(f.maniobra for f in self.propio.values()):
                s += maniobras.strip("\n").split("\n") + [""]
        ya, nombres = set(), {}
        for id, f in self.propio.items():
            lugar = {m: pos("L", self.l["%s.%s" % (id, m)]) for m in f.mem}
            s += ["   " + x if x else x for x in f.subrutina(d, lugar, quien, self.q.largo)]
            t = f.codigo["SUBPROGRAMAS"]
            if t and t not in ya:          # dos bloques iguales comparten sus subprogramas
                ya.add(t)
                s += ["   " + x if x.strip() else "" for x in t.splitlines()] + [""]
        if self.prueba is not None:
            v, x = d.escalar, self.x
            s += """   SUBROUTINE PRUEBA(NS, V)
      ! version de ensayo: suma la perturbacion a la senal elegida, desde t = 1 s, y registra todas
      INTEGER, INTENT(IN) :: NS
      REAL, INTENT(INOUT) :: V
      REAL :: T
      T = {t} - 1.0
      ! los flancos van en t+, igual que las maniobras de PSSE
      IF ({kp} /= 2) T = T - 0.5*{dt}
      IF (NS == {senal} .AND. T > -0.25*{dt}) THEN
         IF ({kp} /= 2) T = T + 0.5*{dt}
         T = MAX(T, 0.0)
         SELECT CASE ({forma})
         CASE (1)
            V = V + {amp}
         CASE (2)
            V = V + {amp}*MIN(T/{par}, 1.0)
         CASE (3)
            IF (T < {par} + MERGE(-0.25, 0.25, {kp} == 2)*{dt}) V = V + {amp}
         CASE (4)
            V = V + {amp}*SIN(6.2831853*{par}*T)
         END SELECT
      END IF
      IF (MODE == 3) {pone}
   END SUBROUTINE PRUEBA
""".format(t=v("TIME"), kp=v("KPAUSE"), dt=v("DELT"), pone=d.pone("VAR", "L+NS+%d" % (self.nv - 1), "V"), **x).split("\n")
        return ["CONTAINS", ""] + s if s else []

    def _revisa_sub(self, principal=True):
        tipos = {c.tipo for c in self.activos} & set(B.CON_DATOS)
        if not self.ns and not tipos:
            return []
        s = """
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
                 TXT = 'tiene un tiempo nulo o datos de la curva no validos'
              CASE (5)
                 TXT = 'no llega al valor inicial con su curva'
              CASE DEFAULT
                 RETURN
              END SELECT
              WRITE(DBUF01, '(A,I7,1X,5A)') ' %s en ', %s, TRIM(%s), ': ', BLOQUE, ' ', TRIM(TXT)
              CALL REPORTS(%s, DBUF01, 1)
           END SUBROUTINE REVISA
        """ % (self.doc.nombre, self.d.senal(self.q.numero), self.d.senal(self.q.id(self.d.version)) or "' '", self.d.escalar("IPRT"))
        s = textwrap.indent(textwrap.dedent(s).strip(), "   ")
        if not principal:
            return "".join(B.AUXILIARES[t] for t in sorted(tipos)).split("\n") if tipos else []
        return (s + "\n" + "".join(B.AUXILIARES[t] for t in sorted(tipos))).split("\n") + (
            [] if tipos else [""])

    def _dyr(self):
        doc = self.doc
        ns = sum(len(c.bloque.estados) for c in doc.componentes.values())
        ni, nc, nv = (self.ni, self.nc, self.nvt) if hasattr(self, "ni") else (
            len(doc.icon) + len(self.q.guarda), len(doc.con), len(doc.orden_var) + len(self.reserva))
        s = [self.q.registro(self.d.version).format(M="'%s' %d %d %d %d %d %d" % (doc.nombre, doc.ic, doc.it, ni, nc, ns, nv), **self.sitio)]
        q = self.prueba if hasattr(self, "ni") else None
        datos = [("'%s'" if self._es_texto(f.nombre) else "%s") % self.valor[f.nombre] for f in doc.icon]
        datos += [self.sitio[k] if CAMPOS[k].clase == "barra" else "'%s'" % self.sitio[k] for k in self.q.guarda]
        if getattr(self, "icon_rama", None) is not None:
            datos += ["0"] * 3
        if q is not None:
            datos += [str(q.get("senal", 0)), str(int(q.get("solo", False))), str(FORMAS.index(q.get("forma", "escalon")) + 1)]
        datos += [real(self.valor[f.nombre]) for f in doc.con]
        if q is not None:
            datos += [real(q.get("amp", 0.0)), real(q.get("par", 1.0))]
        s += ["   " + "  ".join(datos[i:i + 6]) for i in range(0, len(datos), 6)]
        return "\n".join(s) + " /\n"


def _une(descripcion, unidad):
    return ("%s (%s)" % (descripcion, unidad) if descripcion and unidad else descripcion or unidad)


def _parte(linea, largo=120):
    """Corta con & las líneas largas, siempre en un espacio fuera de comillas."""
    n = len(re.match(r"(?:'[^']*'|\"[^\"]*\"|[^'\"!])*", linea).group(0))
    if len(linea) > largo and linea[n:n + 1] == "!" and linea[:n].strip():         # la nota del final va en su propia línea
        return [(linea[:n][:len(linea) - len(linea.lstrip())] + linea[n:])[:132]] + _parte(linea[:n].rstrip(), largo)
    if len(linea) <= largo or linea.lstrip().startswith("!"):
        return [linea[:132]]
    sangria = " " * (len(linea) - len(linea.lstrip()) + 3)
    r = []
    while len(linea) > largo:
        dentro, corte = "", 0
        for i, ch in enumerate(linea[:largo]):
            if ch in "'\"" and dentro in ("", ch):
                dentro = "" if dentro else ch
            elif ch == " " and not dentro and i > len(sangria):
                corte = i
        if not corte:
            break
        r.append(linea[:corte] + " &")
        linea = sangria + linea[corte + 1:]
    return r + [linea]
