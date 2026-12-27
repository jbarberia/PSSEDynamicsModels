"""Pestaña de pruebas: compila el modelo, lo corre en PSSE y muestra la respuesta."""
import hashlib
import os
import shutil
import sys
import tempfile

from PyQt5.QtCore import QProcess, Qt, pyqtSignal
from PyQt5.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                             QPlainTextEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .. import ensayo as E
from .codigo import Codigo
from .graficos import SERIES, Grafico

NOMBRES = {"ETRM": "Tensión en bornes (pu)", "EFD": "Tensión de campo EFD (pu)", "PMEC": "Potencia mecánica (pu)",
           "SPD": "Desvío de velocidad (pu)", "POWR": "Potencia activa (pu, 100 MVA)", "VARS": "Potencia reactiva (pu, 100 MVA)",
           "VOTH": "Señal del estabilizador (pu)", "VUEL": "Limitador de subexcitación (pu)", "VOEL": "Limitador de sobreexcitación (pu)"}
TIPO = {"EXC": "EXC", "GOV": "GOV", "STAB": "STAB", "UEL": "MINXL", "OEL": "MAXXL"}
PRINCIPAL = {"EXC": ("ETRM", "EFD"), "GOV": ("PMEC", "SPD"), "STAB": ("VOTH", "POWR"), "UEL": ("VUEL", "VARS"), "OEL": ("VOEL", "EFD")}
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

        self.ensayo = QComboBox()
        self.ayuda = QLabel()
        self.ayuda.setWordWrap(True)
        self.ayuda.setStyleSheet("color:#5d6b7e")
        self.amp, self.t, self.dt, self.p, self.x, self.h = (QLineEdit(v) for v in ("0.02", "10", "0.005", "80", "0.4", "4"))
        self.rotulo_amp = QLabel("Amplitud")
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
        for t, w in ((self.rotulo_amp, self.amp), ("Duración (s)", self.t), ("Paso (s)", self.dt), ("Potencia (MW)", self.p),
                     ("Reactancia de línea (pu)", self.x), ("Inercia H (s)", self.h)):
            f.addRow(t, w)
        f.addRow(self.otra)
        f.addRow(self.superponer)
        f.addRow(QLabel("Comparar con otro modelo (registro .dyr, barra 1):"))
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
        self.otra.setText("Correr también en PSSE %d" % (34 if self.pagina.doc.psse == 36 else 36))

    def _elige(self):
        e = E.ENSAYOS.get(self.ensayo.currentData())
        if e:
            self.ayuda.setText(e.ayuda)
            self.amp.setText("%g" % e.amplitud)
            self.amp.setEnabled(bool(e.unidad))
            self.rotulo_amp.setText("Duración de la falla (s)" if e.unidad == "s" else "Amplitud (%s)" % e.unidad if e.unidad else "Amplitud")

    def _datos(self):
        r = {}
        for k, w, nombre, minimo, maximo in (("amp", self.amp, "la amplitud", -10, 10), ("t", self.t, "la duración", 1.5, 300),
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
        except ValueError as e:
            return self._fin(str(e), False)
        otro = self.estandar.toPlainText().strip()
        if otro and not otro.endswith("/"):
            return self._fin("El registro .dyr de comparación tiene que terminar en /", False)
        d = self._carpeta()
        versiones = [doc.psse] + ([70 - doc.psse] if self.otra.isChecked() else [])
        self.cola, self.nuevas = [], []
        self.t0 = 0.0 if self.ensayo.currentData() in ("vacio", "aislado") else 1.0
        acompana = E.ACOMPANAN[doc.clase]
        for v in versiones:
            r = generar(doc, v)
            clave = (v, hashlib.md5(r.codigo.encode()).hexdigest()[:10])
            dll = self.dlls.get(clave)
            if not dll:
                dll = os.path.join(d, "u%d_%s" % clave, "%s.dll" % doc.nombre.lower())
                os.makedirs(os.path.dirname(dll), exist_ok=True)
                f90 = os.path.join(os.path.dirname(dll), doc.nombre + ".f90")
                self._escribe(f90, r.codigo)
                self.cola.append(("Compilando para PSSE %d…" % v, sys.executable, [COMPILADOR, str(v), dll, f90],
                                  lambda rc, dll=dll, clave=clave: self._compilado(rc, clave, dll)))
            # el registro propio va siempre a la barra 1, que es la del caso de prueba
            propio = r.dyr.split(None, 3)
            self._una("%s, PSSE %d" % (doc.nombre, v), v, dll, acompana + "1 'USRMDL' '1' " + propio[3], datos, "m%d" % v)
        if otro:
            self._una("Comparación, PSSE %d" % doc.psse, doc.psse, "-", acompana + otro + "\n", datos, "c%d" % doc.psse)
        self.boton.setText("Detener")
        self.registro.setEnabled(False)
        self._sigue()

    @staticmethod
    def _escribe(ruta, t):
        with open(ruta, "w", encoding="ascii", errors="replace") as f:
            f.write(t)

    def _una(self, titulo, v, dll, dyr, datos, sal):
        sal = os.path.join(self.dir, sal)
        self._escribe(sal + "_modelo.dyr", dyr)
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
        avisos = [x.strip() for x in self.log.splitlines() if " arranca por " in x or " tiene ganancia cero" in x]
        self.nuevas.append((titulo, E.leer(sal + ".csv"), rc == 3, avisos))
        self._sigue()

    def _fin(self, texto, bien):
        self.cola = []
        self.boton.setText("Compilar y correr")
        self.registro.setEnabled(bool(getattr(self, "log", "")))
        self.estado.setText(texto if bien else "<span style='color:#c62828'>%s</span>" % texto)
        self.terminado.emit(bien)

    # ---- resultado ---------------------------------------------------------------------------------------------------
    def _termina(self):
        if self.corridas:
            self.anterior = ("Corrida anterior",) + tuple(self.corridas[0][1:])
        self.corridas = self.nuevas
        self._lista()
        self.dibujar()
        t = []
        for n, datos, mala, avisos in self.corridas:
            t.append("<b>%s</b>: %s" % (n, "<span style='color:#c62828'>condiciones iniciales sospechosas</span>" if mala
                                        else "corrió bien"))
            t += ["<span style='color:#c62828'>%s</span>" % a for a in avisos[:4]]
            s = next((c for c in datos if c.startswith(PRINCIPAL[self.clase][0])), None)
            if s and self.ensayo.currentData() in ("vref", "gref", "vacio", "aislado"):
                m = E.medidas(datos["time"], datos[s], self.t0)
                x = "%s: de %.4f a %.4f" % (NOMBRES[PRINCIPAL[self.clase][0]].split(" (")[0], m["inicial"], m["final"])
                for k, formato in (("sobrepico", "sobrepico %.1f %%"), ("subida", "subida 10–90 %% %.3f s"),
                                   ("establecimiento", "establecimiento al 5 %% %.2f s")):
                    if m[k] is not None:
                        x += ", " + formato % m[k]
                t.append(x)
            elif self.ensayo.currentData() == "flat":
                k, dv = max(((c, max(y) - min(y)) for c, y in datos.items() if c != "time"), key=lambda q: q[1])
                t.append("Mayor movimiento: %.2g en %s" % (dv, self.nombre(k)))
        self._fin("<br>".join(t), True)

    def nombre(self, canal):
        """Nombre visible de un canal: los VAR y STATE llevan el del componente."""
        doc = self.pagina.doc
        for pre, lista in ((TIPO[self.clase] + "_VAR", doc.orden_var), (TIPO[self.clase] + "_STATE", [i for i, _, _ in doc.estados()])):
            if canal.startswith(pre) and canal[len(pre):].isdigit() and int(canal[len(pre):]) < len(lista):
                i = lista[int(canal[len(pre):])]
                return "%s (%s)" % (i, "VAR" if pre.endswith("VAR") else "STATE")
        return next((v for k, v in NOMBRES.items() if canal.startswith(k)), canal)

    def _lista(self):
        antes = {self.senales.item(i).data(Qt.UserRole) for i in range(self.senales.count())
                 if self.senales.item(i).checkState() == Qt.Checked}
        canales = [c for c in self.corridas[0][1] if c != "time"]
        elegidas = antes & set(canales) or {c for c in canales if c.startswith(PRINCIPAL[self.clase])}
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
                propios = c.startswith(TIPO[self.clase] + "_")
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
