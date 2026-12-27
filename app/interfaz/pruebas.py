"""Pestaña de pruebas: compila el modelo, lo corre en PSSE y muestra la respuesta."""
import hashlib
import os
import re
import shutil
import sys
import tempfile

from PyQt5.QtCore import QProcess, Qt, pyqtSignal
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .. import ensayo as E
from ..catalogo import CLASES, EQUIPOS
from ..ensayo import caso
from ..ensayo.modelo import DE_MAQUINA, preparar, reserva
from .codigo import Codigo
from .graficos import SERIES, Grafico

NOMBRES = {"ETRM": "Tensión en bornes (pu)", "EFD": "Tensión de campo EFD (pu)", "PMEC_LP": "Potencia mecánica, baja presión (pu)",
           "PMEC": "Potencia mecánica (pu)",
           "SPD": "Desvío de velocidad (pu)", "POWR": "Potencia activa (pu, 100 MVA)", "VARS": "Potencia reactiva (pu, 100 MVA)",
           "VOTH": "Señal del estabilizador (pu)", "VUEL": "Limitador de subexcitación (pu)", "VOEL": "Limitador de sobreexcitación (pu)",
           "V_BARRA3": "Tensión en la barra 3 (pu)", "V_BARRA4": "Tensión en la barra 4 (pu)", "F_BARRA3": "Desvío de frecuencia en la barra 3 (pu)",
           "P_RAMA34": "Potencia activa 3-4 (MW)", "Q_RAMA34": "Potencia reactiva 3-4 (Mvar)", "P_RAMA13": "Potencia activa 1-3 (MW)",
           "Q_RAMA13": "Potencia reactiva 1-3 (Mvar)", "V_EQUIPO": "Tensión del equipo (pu)", "P_EQUIPO": "Potencia activa del equipo (pu, 100 MVA)",
           "Q_EQUIPO": "Potencia reactiva del equipo (pu, 100 MVA)"}
_PRINCIPAL = {"EXC": ("ETRM", "EFD"), "GOV": ("PMEC", "SPD"), "STAB": ("VOTH", "POWR"), "UEL": ("VUEL", "VARS"), "OEL": ("VOEL", "EFD"), "REL": ("ETRM", "POWR"),
              "COMP": ("ETRM", "EFD"), "LCFB": ("PMEC", "POWR"), "GEN": ("SPD", "POWR"), "XGOV": ("PMEC", "SPD"), "PMAQ": ("ETRM", "POWR")}


def tipo_canal(clase):
    """Con qué empiezan los canales propios del modelo."""
    return DE_MAQUINA.get(clase, "MOD")


def principal(clase):
    return _PRINCIPAL.get(clase) or (("P_EQUIPO", "Q_EQUIPO") if CLASES[clase].equipo == "EOL" else ("V_BARRA3", "P_RAMA34"))


FORMAS = (("escalon", "Escalón", ""), ("rampa", "Rampa", "Duración de la rampa (s)"), ("pulso", "Pulso", "Duración del pulso (s)"),
          ("seno", "Senoidal", "Frecuencia (Hz)"))
COMPILADOR = os.path.join(os.path.dirname(E.AQUI), "fortran", "compilar.py")


class Pruebas(QWidget):
    terminado = pyqtSignal(bool)
    compilando = False                     # el compilador de PSSE usa una carpeta común: una compilación por vez en el programa

    def __init__(self, pagina):
        super().__init__()
        self.pagina = pagina               # da el documento y el código actual
        self.dir = None
        self.proceso, self.cola = None, []
        self.dlls = {}                     # (versión, resumen del código) -> dll
        self.corridas, self.anterior = [], None
        self.graficos = []
        self.vars, self.ests, self.sens, self.finales = [], [], [], []       # nombres de los canales de la última corrida
        self.blanco = None                 # señal, VAR o CON que se perturbó en la última corrida
        self.antes = None

        self.ensayo = QComboBox()
        self.ayuda = QLabel()
        self.ayuda.setWordWrap(True)
        self.ayuda.setStyleSheet("color:#5d6b7e")
        self.amp, self.t, self.dt, self.p, self.x, self.h = (QLineEdit(v) for v in ("0.02", "10", "0.005", "80", "0.4", "4"))
        self.rotulo_amp = QLabel("Amplitud")
        self.que, self.forma, self.par = QComboBox(), QComboBox(), QLineEdit("1")
        self.que.setMaxVisibleItems(25)
        self.rotulo_par = QLabel()
        for k, t, _ in FORMAS:
            self.forma.addItem(t, k)
        self.solo = QCheckBox("Modelo solo: la red no se entera")
        self.solo.setChecked(True)
        self.otra = QCheckBox("Correr también en la otra versión")
        self.superponer = QCheckBox("Superponer la corrida anterior")
        self.estandar = QPlainTextEdit()
        self.estandar.setPlaceholderText("Opcional. Ej.: 1 'SEXS' 1 0.1 10 100 0.05 0 5 /")
        self.estandar.setFixedHeight(56)
        self.boton = QPushButton("Compilar y correr")
        self.boton.clicked.connect(lambda: self.correr() if not self.proceso else self.cancelar())
        self.estado = QLabel()
        self.estado.setWordWrap(True)
        self.estado.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.registro = QPushButton("Ver registro de PSSE")
        self.registro.setEnabled(False)
        self.registro.clicked.connect(self.ver_registro)
        f = QFormLayout()
        f.addRow("Ensayo", self.ensayo)
        f.addRow(self.ayuda)
        self.rotulo_que, self.rotulo_forma = QLabel("Perturbar"), QLabel("Forma")
        f.addRow(self.rotulo_que, self.que)
        f.addRow(self.rotulo_forma, self.forma)
        f.addRow(self.rotulo_par, self.par)
        f.addRow(self.solo)
        for t, w in ((self.rotulo_amp, self.amp), ("Duración (s)", self.t), ("Paso (s)", self.dt), ("Potencia (MW)", self.p),
                     ("Reactancia de línea (pu)", self.x), ("Inercia H (s)", self.h)):
            f.addRow(t, w)
        f.addRow(self.otra)
        f.addRow(self.superponer)
        self.rotulo_otro = QLabel()
        f.addRow(self.rotulo_otro)
        f.addRow(self.estandar)
        f.addRow(self.boton)
        f.addRow(self.estado)
        f.addRow(self.registro)
        self.senales = QListWidget()
        self.senales.itemChanged.connect(self.dibujar)
        izq = QWidget()
        izq.setFixedWidth(330)
        v = QVBoxLayout(izq)
        v.addLayout(f)
        v.addWidget(QLabel("Señales"))
        v.addWidget(self.senales, 1)
        self.leyenda = QLabel()
        self.leyenda.setContentsMargins(74, 6, 0, 0)
        self.lugar = QWidget()
        self.lugar.setStyleSheet("background:#ffffff")
        self.pila = QVBoxLayout(self.lugar)
        self.pila.setSpacing(2)
        rueda = QScrollArea()
        rueda.setWidgetResizable(True)
        rueda.setWidget(self.lugar)
        rueda.setFrameShape(QScrollArea.NoFrame)
        der = QVBoxLayout()
        der.setSpacing(0)
        der.addWidget(self.leyenda)
        der.addWidget(rueda, 1)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        izq_r = QScrollArea()
        izq_r.setWidget(izq)
        izq_r.setWidgetResizable(True)
        izq_r.setFixedWidth(352)
        izq_r.setFrameShape(QScrollArea.NoFrame)
        h.addWidget(izq_r)
        h.addLayout(der, 1)
        self.ensayo.currentIndexChanged.connect(self._elige)
        for w in (self.que, self.forma):
            w.currentIndexChanged.connect(self._filas)
        self.clase = None
        self.actualizar()

    # ---- formulario --------------------------------------------------------------------------------------------------
    def actualizar(self):
        """Ofrece los ensayos que corresponden a la clase del modelo."""
        c = self.pagina.doc.clase
        if c != self.clase:
            self.clase = c
            self.ensayo.clear()
            for k, e in E.ENSAYOS.items():
                if c in e.clases:
                    self.ensayo.addItem(e.titulo, k)
            q = CLASES[c].equipo
            v = {"BARRA": "1"} if c in DE_MAQUINA else caso.lugar(q)
            campos = EQUIPOS[q].campos
            self.rotulo_otro.setText("Comparar con otro modelo (registro .dyr, %s):" % (
                "nombre EQUIPO" if "NOMBRE" in campos else "instancia 1" if "INSTANCIA" in campos else "barra %s" % v["BARRA"]))
        self._opciones()
        self.otra.setText("Correr también en PSSE %d" % (34 if self.pagina.doc.psse == 36 else 36))

    def _opciones(self):
        """Lo que se puede perturbar: cada señal del diagrama, los VAR que el modelo recuerda y los CON."""
        doc = self.pagina.doc
        r = getattr(self.pagina, "resultado", None)
        if not r or not r.codigo:          # con errores en el diagrama se deja la lista como estaba
            return self._filas()
        tipos = {i: c.tipo for i, c in doc.plano().componentes.items()}
        op = [("Señal %s" % t, "senal:%d" % n) for n, (t, i) in sorted(
            enumerate(r.senales, 1), key=lambda x: tipos.get(x[1][1]) not in ("ENTRADA", "REFERENCIA"))]        # primero las entradas
        scopes = {i for i, t in tipos.items() if t == "SCOPE"}      # se vuelven a calcular: no se perturban
        op += [("VAR %s" % n, "var:%d" % k) for k, n in enumerate(doc.orden_var, len(reserva(doc.clase))) if n not in scopes and not n.endswith(".ULTIMO")]
        op += [("CON %s" % f.nombre, "con:%d" % k) for k, f in enumerate(doc.con)]
        if op != [(self.que.itemText(i), self.que.itemData(i)) for i in range(self.que.count())]:
            antes = self.que.currentText()
            self.que.blockSignals(True)
            self.que.clear()
            for t, k in op:
                self.que.addItem(t, k)
            self.que.setCurrentIndex(max(0, self.que.findText(antes)))
            self.que.blockSignals(False)
        self._filas()

    def _filas(self, *_):
        """Muestra sólo los datos que usa el ensayo elegido."""
        senal = self.ensayo.currentData() == "senal"
        forma = senal and str(self.que.currentData()).startswith("senal")
        rotulo = next(t for k, _, t in FORMAS if k == self.forma.currentData()) if forma else ""
        for w, si in ((self.rotulo_que, senal), (self.que, senal), (self.solo, senal), (self.rotulo_forma, forma), (self.forma, forma),
                      (self.rotulo_par, bool(rotulo)), (self.par, bool(rotulo))):
            w.setVisible(si)
        self.rotulo_par.setText(rotulo)
        self.estandar.setEnabled(not senal)

    def _elige(self):
        e = E.ENSAYOS.get(self.ensayo.currentData())
        if e:
            self.ayuda.setText(e.ayuda)
            self.amp.setText("%g" % e.amplitud)
            self.amp.setEnabled(bool(e.unidad))
            self.rotulo_amp.setText("Duración de la falla (s)" if e.unidad == "s" else "Amplitud (%s)" % e.unidad if e.unidad else "Amplitud")
            if e.titulo == E.ENSAYOS["senal"].titulo:
                self.amp.setEnabled(True)
                self.rotulo_amp.setText("Amplitud (se suma)")
            self._filas()

    def _datos(self):
        r = {}
        for k, w, nombre, minimo, maximo in (("amp", self.amp, "la amplitud", *((-1e6, 1e6) if self.ensayo.currentData() == "senal" else (-10, 10))), ("t", self.t, "la duración", 1.5, 300),
                                             ("dt", self.dt, "el paso", 0.0001, 0.02), ("p", self.p, "la potencia", 1, 119),
                                             ("x", self.x, "la reactancia", 0.01, 2), ("h", self.h, "la inercia", 0.5, 20)):
            try:
                r[k] = float(w.text().replace(",", "."))
            except ValueError:
                raise ValueError("Falta un número en %s" % nombre)
            if not minimo <= r[k] <= maximo:
                raise ValueError("Revisar %s: va de %g a %g" % (nombre, minimo, maximo))
        if self.ensayo.currentData() == "falla" and not 0 < r["amp"] < r["t"] - 1:
            raise ValueError("Revisar la duración de la falla")
        return r

    def _perturba(self, datos):
        """Datos de la versión de ensayo (ver `generar`), y lo que hace falta agregar a la corrida."""
        if self.que.currentData() is None:
            raise ValueError("El modelo no tiene nada para perturbar")
        que, n = self.que.currentData().split(":")
        doc = self.pagina.doc
        q = dict(senal=int(n) if que == "senal" else 0, solo=int(self.solo.isChecked()), forma="escalon", amp=0.0, par=1.0)
        extra = dict(tipo=doc.clase, modelo=doc.nombre)
        if que != "senal":
            return q, dict(extra, **{que: n})
        q.update(forma=self.forma.currentData(), amp=datos["amp"])
        if q["forma"] != "escalon":
            try:
                q["par"] = float(self.par.text().replace(",", "."))
            except ValueError:
                q["par"] = 0.0
            if not 0 < q["par"] <= 300:
                raise ValueError("Revisar: %s tiene que ser mayor que 0 y hasta 300" % self.rotulo_par.text())
            if q["forma"] == "seno" and q["par"] * datos["dt"] > 0.05:
                raise ValueError("Con ese paso la senoidal queda mal descripta: hacen falta 20 pasos por ciclo o más")
            if q["forma"] == "pulso":
                extra["corte"] = 1.0 + q["par"]
        return q, extra

    # ---- corrida -----------------------------------------------------------------------------------------------------
    def _carpeta(self):
        if not self.dir:
            self.dir = tempfile.mkdtemp(prefix="editor-psse-")
        return self.dir

    def cerrar(self):
        self.cancelar()
        if self.dir:
            shutil.rmtree(self.dir, ignore_errors=True)       # carpeta temporal propia
            self.dir = None

    def correr(self):
        from ..fortran import generar
        if self.proceso:
            return
        self.pagina.regenerar()
        doc = self.pagina.doc
        if not self.pagina.resultado.codigo:
            return self._fin("No se puede probar: el diagrama tiene errores (se ven abajo).", False)
        try:
            datos = self._datos()
            prueba, extra = self._perturba(datos) if self.ensayo.currentData() == "senal" else (None, {})
        except ValueError as e:
            return self._fin(str(e), False)
        otro = self.estandar.toPlainText().strip() if prueba is None else ""
        self.nuevo_blanco = self.que.currentData() if prueba else None
        fijos = self.vars, self.ests, self.sens
        self.vars, self.ests = reserva(doc.clase) + list(doc.orden_var), [i for i, _, _ in doc.estados()]
        self.sens, self.finales = [t for t, _ in self.pagina.resultado.senales] if prueba else [], self.pagina.resultado.finales
        self.otros_canales = fijos != (self.vars, self.ests, self.sens)
        if otro and not otro.endswith("/"):
            return self._fin("El registro .dyr de comparación tiene que terminar en /", False)
        d = self._carpeta()
        versiones = [doc.psse] + ([70 - doc.psse] if self.otra.isChecked() else [])
        self.cola, self.nuevas = [], []
        self.t0 = 0.0 if self.ensayo.currentData() in ("vacio", "aislado") else 1.0
        pre = preparar(doc)
        self.notas = pre.notas
        if pre.equipo:
            extra = dict(extra, tipo=doc.clase, modelo=doc.nombre, equipo=pre.equipo)
        for v in versiones:
            r = generar(pre.doc, v, prueba, pre.lugar)
            otros = [generar(q, v, lugar=pre.lugar) for q in pre.otros]          # los demás modelos que necesita el equipo
            codigo = "\n".join(x.codigo for x in [r] + otros)
            clave = (v, hashlib.md5(codigo.encode()).hexdigest()[:10])
            dll = self.dlls.get(clave)
            if not dll:
                dll = os.path.join(d, "u%d_%s" % clave, "%s.dll" % doc.nombre.lower())
                os.makedirs(os.path.dirname(dll), exist_ok=True)
                f90 = os.path.join(os.path.dirname(dll), doc.nombre + ".f90")
                self._escribe(f90, codigo)
                self.cola.append(("Compilando para PSSE %d…" % v, sys.executable, [COMPILADOR, str(v), dll, f90],
                                  lambda rc, dll=dll, clave=clave: self._compilado(rc, clave, dll)))
            fijos = pre.fijos + "".join(x.dyr for x in otros)
            self._una("%s, PSSE %d" % (doc.nombre, v), v, dll, fijos, r.dyr, dict(datos, **extra), "m%d" % v)
            if otro and v == doc.psse:
                compara = "Comparación, PSSE %d" % v, v, dll if otros else "-", fijos, otro + "\n", dict(datos, **dict(extra, modelo="-") if pre.equipo else {}), "c%d" % v
        if otro:
            self._una(*compara)
        self.boton.setText("Detener")
        self.registro.setEnabled(False)
        self._sigue()

    @staticmethod
    def _escribe(ruta, t):
        with open(ruta, "w", encoding="ascii", errors="replace") as f:
            f.write(t)

    def _una(self, titulo, v, dll, fijos, dyr, datos, sal):
        sal = os.path.join(self.dir, sal)
        if "equipo" in datos:              # el modelo que se prueba va aparte
            self._escribe(sal + "_modelo.dyr", fijos)
            self._escribe(sal + "_modelo.dyr.prop", dyr)
        else:
            self._escribe(sal + "_modelo.dyr", fijos + dyr)
        for x in (".csv", ".log", ".out"):
            if os.path.exists(sal + x):
                os.remove(sal + x)
        py, args = E.orden(v, dll, sal + "_modelo.dyr", self.ensayo.currentData(), sal, **datos)
        self.cola.append(("Corriendo %s…" % titulo, py, args, lambda rc: self._corrido(rc, titulo, sal)))

    def _sigue(self):
        if not self.cola:
            return self._termina()
        texto, prog, args, fin = self.cola.pop(0)
        if args[0] == COMPILADOR:
            if Pruebas.compilando:
                return self._fin("Hay otra compilación en curso; esperar a que termine.", False)
            Pruebas.compilando = True
        self.estado.setText(texto)
        p = self.proceso = QProcess(self)
        p.setProcessChannelMode(QProcess.MergedChannels)
        p.setWorkingDirectory(self.dir)

        def listo(rc):
            if self.proceso is not p:
                return
            if args[0] == COMPILADOR:
                Pruebas.compilando = False
            self.salida = bytes(p.readAll()).decode("utf-8", "replace")
            self.proceso = None
            fin(rc)
        p.finished.connect(lambda rc, est: listo(rc if est == QProcess.NormalExit else -1))
        p.errorOccurred.connect(lambda e: listo(-2) if e == QProcess.FailedToStart else None)
        p.start(prog, args)

    def cancelar(self):
        p, self.proceso, self.cola = self.proceso, None, []
        if p:
            p.kill()
            p.waitForFinished(3000)
            Pruebas.compilando = False
            self._fin("Detenido.", False)

    def _compilado(self, rc, clave, dll):
        if rc:
            self.log = self.salida
            err = [x.strip() for x in self.salida.splitlines() if "error" in x.lower()]
            return self._fin("No compila en PSSE %d. %s" % (clave[0], " ".join(err[:2])), False)
        self.dlls[clave] = dll
        self._sigue()

    def _corrido(self, rc, titulo, sal):
        self.log = self.salida
        if os.path.exists(sal + ".log"):
            with open(sal + ".log", encoding="utf-8", errors="replace") as f:
                self.log = f.read()
        if rc not in (0, 3) or not os.path.exists(sal + ".csv"):
            if rc == -2:
                return self._fin("No se encontró el Python de esa versión de PSSE.", False)
            ult = [x.strip() for x in self.salida.splitlines() if x.strip()]
            return self._fin("%s: no corrió. %s" % (titulo, next((x for x in ult if "ERROR" in x), ult[-1] if ult else "")), False)
        propio = re.compile(r"\s*%s en +\d+ " % re.escape(self.pagina.doc.nombre))
        avisos = list(dict.fromkeys(x.strip() for x in self.log.splitlines() if propio.match(x)))
        avisos += [x.split("ERROR ")[1].strip().capitalize() for x in self.salida.splitlines() if "ERROR el arranque" in x]
        self.nuevas.append((titulo, E.leer(sal + ".csv"), rc == 3, avisos))
        self._sigue()

    def _fin(self, texto, bien):
        self.cola = []
        self.boton.setText("Compilar y correr")
        self.registro.setEnabled(bool(getattr(self, "log", "")))
        self.estado.setText(texto if bien else "<span style='color:#c62828'>%s</span>" % texto)
        self.estado.setMinimumHeight(self.estado.heightForWidth(310))
        self.terminado.emit(bien)

    # ---- resultado ---------------------------------------------------------------------------------------------------
    def _termina(self):
        if self.corridas:
            self.anterior = ("Corrida anterior",) + tuple(self.corridas[0][1:])
            if self.otros_canales:         # cambió el modelo o el ensayo: sólo se puede comparar lo de la máquina
                self.anterior = (self.anterior[0], {k: y for k, y in self.anterior[1].items()
                                                    if not k.startswith(tipo_canal(self.clase) + "_")}) + self.anterior[2:]
        self.corridas, self.blanco = self.nuevas, self.nuevo_blanco
        self._lista()
        self.dibujar()
        t = list(self.notas)
        for n, datos, mala, avisos in self.corridas:
            t.append("<b>%s</b>: %s" % (n, "<span style='color:#c62828'>condiciones iniciales sospechosas</span>" if mala
                                        else "corrió bien"))
            t += [("%s" if " t = " in a else "<span style='color:#c62828'>%s</span>") % a for a in avisos[:6]]
            if len(avisos) > 6:
                t.append("Hay %d avisos más en el registro" % (len(avisos) - 6))
            if self.blanco:
                escalon = not self.blanco.startswith("senal") or self.forma.currentData() == "escalon"
                for n in self.finales if escalon else []:
                    c = self._canal(len(self.vars) + n - 1)
                    if n and c in datos:
                        t.append(self._respuesta(self.nombre(c).replace(" (señal)", ""), datos["time"], datos[c]))
            s = next((c for c in datos if c.startswith(principal(self.clase)[0])), None)
            if s and self.ensayo.currentData() in ("vref", "gref", "vacio", "aislado"):
                t.append(self._respuesta(NOMBRES[principal(self.clase)[0]].split(" (")[0], datos["time"], datos[s]))
            elif self.ensayo.currentData() == "flat":
                k, dv = max(((c, max(y) - min(y)) for c, y in datos.items() if c != "time"), key=lambda q: q[1])
                t.append("Mayor movimiento: %.2g en %s" % (dv, self.nombre(k)))
        self._fin("<br>".join(t), True)

    def _canal(self, n, que="VAR"):
        return "%s_%s%d" % (tipo_canal(self.clase), que, n)

    def _respuesta(self, nombre, t, y):
        m = E.medidas(t, y, self.t0)
        x = "%s: de %.4f a %.4f" % (nombre, m["inicial"], m["final"])
        for k, formato in (("sobrepico", "sobrepico %.1f %%"), ("subida", "subida 10–90 %% %.3f s"),
                           ("establecimiento", "establecimiento al 5 %% %.2f s")):
            if m[k] is not None:
                x += ", " + formato % m[k]
        return x

    def _preferidas(self, canales):
        """Lo que se muestra de entrada."""
        r = {c for c in canales if c.startswith(principal(self.clase))} if not self.blanco or not self.solo.isChecked() else set()
        if self.blanco:
            que, n = self.blanco.split(":")
            r |= {self._canal(len(self.vars) + k - 1) for k in self.finales if k}
            r |= {self._canal(len(self.vars) + int(n) - 1 if que == "senal" else int(n))} if que != "con" else set()
        r |= {self._canal(k) for k, n in enumerate(self.vars) if "." in n and not n.endswith(".ULTIMO")} if CLASES[self.clase].modo in ("rele", "principal") else set()
        return r & set(canales) or set(canales[:1])

    def nombre(self, canal):
        """Nombre visible de un canal: los VAR y STATE llevan el del componente. Sin nombre, es interno del ensayo."""
        n = canal[len(tipo_canal(self.clase)) + 4:]
        if canal.startswith(tipo_canal(self.clase) + "_VAR") and n.isdigit() and int(n) >= len(self.vars) and self.sens:
            n = int(n) - len(self.vars)
            return self.sens[n] + " (señal)" if n < len(self.sens) else ""
        for pre, lista in ((tipo_canal(self.clase) + "_VAR", self.vars), (tipo_canal(self.clase) + "_STATE", self.ests)):
            if canal.startswith(pre) and canal[len(pre):].isdigit() and int(canal[len(pre):]) < len(lista):
                i = lista[int(canal[len(pre):])]
                return "%s (%s)" % (i, "VAR" if pre.endswith("VAR") else "STATE")
        return next((v for k, v in NOMBRES.items() if canal.startswith(k)), canal)

    def _lista(self):
        antes = {self.senales.item(i).data(Qt.UserRole) for i in range(self.senales.count())
                 if self.senales.item(i).checkState() == Qt.Checked}
        canales = [c for c in self.corridas[0][1] if c != "time" and self.nombre(c)]
        clave = self.blanco, self.blanco and self.solo.isChecked(), self.clase, tuple(self.vars)
        elegidas = clave == self.antes and antes & set(canales) or self._preferidas(canales)
        self.antes = clave
        self.senales.blockSignals(True)
        self.senales.clear()
        for c in canales:
            it = QListWidgetItem(self.nombre(c))
            it.setData(Qt.UserRole, c)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if c in elegidas else Qt.Unchecked)
            self.senales.addItem(it)
        self.senales.blockSignals(False)

    def dibujar(self, *_):
        for g in self.graficos:
            self.pila.removeWidget(g)
            g.deleteLater()
        self.graficos = []
        if not self.corridas:
            return
        cs = list(self.corridas) + ([self.anterior] if self.superponer.isChecked() and self.anterior else [])
        cs = cs[:len(SERIES)]
        for i in range(self.senales.count()):
            it = self.senales.item(i)
            c = it.data(Qt.UserRole)
            if it.checkState() == Qt.Checked:
                # el modelo de comparación puede tener otros VAR y STATE: ahí sólo valen los canales de la máquina
                propios = c.startswith(tipo_canal(self.clase) + "_")
                usan = [(k, x) for k, x in enumerate(cs) if c in x[1] and not (propios and x[0].startswith("Comparación"))]
                g = Grafico(it.text(), [(x[0], x[1]["time"], x[1][c]) for _, x in usan])
                g.cursor.connect(self._cursor)
                self.pila.addWidget(g)
                self.graficos.append(g)
        self.leyenda.setText("&nbsp;&nbsp;&nbsp;".join("<span style='color:%s'>━━</span> %s" % (SERIES[k].name(), x[0])
                                                       for k, x in enumerate(cs)) if len(cs) > 1 else "")

    def _cursor(self, x):
        for g in self.graficos:
            g.marcar(x)

    def ver_registro(self):
        d = QDialog(self)
        d.setWindowTitle("Registro de PSSE")
        d.resize(900, 600)
        c = Codigo(False)
        c.poner(self.log)
        QVBoxLayout(d).addWidget(c)
        d.exec_()
