"""Ventana de propiedades de un componente."""
import re

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QComboBox, QCompleter, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from ..catalogo import CLASES, ENTRADAS, SALIDAS
from ..nucleo import ErrorExpresion, FilaCon, nombres_en, traducir
from ..nucleo.expresiones import constante


class Propiedades(QDialog):
    def __init__(self, doc, id, parent=None):
        super().__init__(parent)
        self.doc, self.c = doc, doc.componentes[id]
        self.setWindowTitle("%s: %s" % (id, self.c.bloque.titulo))
        self.setMinimumWidth(460)
        f = QFormLayout(self)
        self.nombre = QLineEdit(id)
        f.addRow("Nombre", self.nombre)
        self.campos, self.filas = {}, {}
        nombres = [x.nombre for x in doc.con + doc.icon]
        for p in self.c.bloque.parametros:
            v = self.c.params[p.nombre]
            caja = None
            if p.clase in ("opcion", "icon"):
                w = QComboBox()
                des = {"ENTRADA": ENTRADAS, "SALIDA": SALIDAS}.get(self.c.tipo, {})
                ops = p.opciones if p.clase == "opcion" else [x.nombre for x in doc.icon]
                for o in ops:
                    w.addItem("%s: %s" % (o, des[o].descripcion) if o in des else {"SI": "Sí", "NO": "No"}.get(o, o), o)
                w.setCurrentIndex(w.findData(v))
                w.currentIndexChanged.connect(self._mira)
                if p.clase == "icon" and not doc.icon:
                    w.setPlaceholderText("La planilla no tiene ICON")
            else:
                w = QLineEdit(v)
                w.textChanged.connect(self._mira)
                if p.clase == "expresion":
                    w.setCompleter(QCompleter(nombres, w))
                    w.completer().setCaseSensitivity(Qt.CaseInsensitive)
                    b = QPushButton("Pasar a CON")
                    b.setToolTip("Crea un CON con este valor y lo pone en su lugar")
                    b.setAutoDefault(False)
                    b.clicked.connect(lambda _, n=p.nombre: self._a_con(n))
                    caja = QWidget()
                    h = QHBoxLayout(caja)
                    h.setContentsMargins(0, 0, 0, 0)
                    h.addWidget(w)
                    h.addWidget(b)
            self.campos[p.nombre] = w
            self.filas[p.nombre] = caja or w
            f.addRow(p.descripcion, caja or w)
        self.nuevos = {}              # CON que se crean al aceptar: nombre -> (valor, descripción)
        self.nota = QLabel()
        self.nota.setWordWrap(True)
        f.addRow(self.nota)
        b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        b.button(QDialogButtonBox.Ok).setText("Aceptar")
        b.button(QDialogButtonBox.Cancel).setText("Cancelar")
        b.accepted.connect(self.accept)
        b.rejected.connect(self.reject)
        f.addRow(b)
        self.nombre.textChanged.connect(self._mira)
        self._mira()

    def valor(self, n):
        w = self.campos[n]
        return (w.currentData() or "") if isinstance(w, QComboBox) else w.text().strip()

    def _a_con(self, n):
        v = constante(self.valor(n))
        if v is None:
            return
        base = re.sub(r"\W", "", "%s_%s" % (n, self.nombre.text().strip().upper()))
        hay, nombre, i = {x.nombre for x in self.doc.con + self.doc.icon} | set(self.nuevos), base, 2
        while nombre in hay:
            nombre, i = "%s_%d" % (base, i), i + 1
        des = next(p.descripcion for p in self.c.bloque.parametros if p.nombre == n)
        self.nuevos[nombre] = (self.valor(n) if nombres_en(self.valor(n)) == set() and _numero(self.valor(n)) else repr(v),
                               "%s de %s" % (des, self.nombre.text().strip().upper()))
        self.campos[n].setText(nombre)

    def _faltan(self):
        hay = {x.nombre for x in self.doc.con + self.doc.icon}
        r = []
        for p in self.c.bloque.parametros:
            if p.clase == "expresion" and self.filas[p.nombre].isEnabled():
                r += [n for n in sorted(nombres_en(self.valor(p.nombre))) if n not in hay and n not in r]
        return r

    def _error(self):
        for p in self.c.bloque.parametros:
            if p.clase == "expresion" and self.filas[p.nombre].isEnabled():
                try:
                    traducir(self.valor(p.nombre), lambda n: "X")
                except ErrorExpresion as e:
                    return "%s: %s" % (p.descripcion, e)
        return ""

    def _mira(self, *_):
        if "LIMITES" in self.campos:
            for n in ("VMAX", "VMIN"):
                self.filas[n].setEnabled(self.valor("LIMITES") == "SI")
        e, faltan = self._error(), self._faltan()
        if e:
            t = "<span style='color:#c62828'>%s</span>" % e
        elif faltan:
            t = "Se agregan a la planilla de CON al aceptar: " + ", ".join(
                "<b>%s</b> = %s" % (n, self.nuevos.get(n, ("0.0",))[0]) for n in faltan)
        else:
            t = "Se puede escribir un número, el nombre de un CON o una cuenta, por ejemplo <i>1/TB</i>." if any(
                p.clase == "expresion" for p in self.c.bloque.parametros) else ""
        self.nota.setText(t)

    def accept(self):
        e = self._error()
        if e:
            self.nota.setText("<b style='color:#c62828'>%s</b>" % e)
            return
        faltan = self._faltan()
        try:
            self.doc.renombrar_componente(self.c.id, self.nombre.text())
        except ValueError as x:
            self.nota.setText("<b style='color:#c62828'>%s</b>" % x)
            return
        for n in self.campos:
            v = self.valor(n)
            p = next(p for p in self.c.bloque.parametros if p.nombre == n)
            self.c.params[n] = v.replace(" ", "") if n in ("SIGNOS", "ENTRADAS") else v.upper() if p.clase == "expresion" else v
        for n in faltan:
            v, d = self.nuevos.get(n, ("0.0", ""))
            self.doc.con.append(FilaCon(n, v, "", d))
        super().accept()


def _numero(t):
    try:
        float(t)
        return True
    except ValueError:
        return False


class DatosModelo(QDialog):
    def __init__(self, doc, parent=None):
        super().__init__(parent)
        self.doc = doc
        self.setWindowTitle("Datos del modelo")
        self.setMinimumWidth(420)
        f = QFormLayout(self)
        self.nombre, self.descripcion = QLineEdit(doc.nombre), QLineEdit(doc.descripcion)
        self.nombre.setMaxLength(16)
        self.clase = QComboBox()
        for k, c in CLASES.items():
            self.clase.addItem("%s (IC=%d)" % (c.descripcion, c.ic), k)
        self.clase.setCurrentIndex(self.clase.findData(doc.clase))
        self.barra, self.maquina = QLineEdit(doc.barra), QLineEdit(doc.maquina)
        for t, w in (("Nombre de la subrutina", self.nombre), ("Descripción", self.descripcion), ("Clase", self.clase),
                     ("Barra (para el .dyr)", self.barra), ("Máquina (para el .dyr)", self.maquina)):
            f.addRow(t, w)
        self.nota = QLabel()
        f.addRow(self.nota)
        b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        b.button(QDialogButtonBox.Ok).setText("Aceptar")
        b.button(QDialogButtonBox.Cancel).setText("Cancelar")
        b.accepted.connect(self.accept)
        b.rejected.connect(self.reject)
        f.addRow(b)

    def accept(self):
        n = self.nombre.text().strip().upper()
        if not re.match(r"[A-Z][A-Z0-9_]*\Z", n):
            self.nota.setText("<b style='color:#c62828'>El nombre lleva letras, números y _, y empieza con letra</b>")
            return
        if not re.match(r"\d{1,6}\Z", self.barra.text().strip()) or not re.match(r"\w{1,2}\Z", self.maquina.text().strip()):
            self.nota.setText("<b style='color:#c62828'>La barra es un número y la máquina, uno o dos caracteres</b>")
            return
        d = self.doc
        d.nombre, d.descripcion, d.clase = n, self.descripcion.text().strip(), self.clase.currentData()
        d.barra, d.maquina = self.barra.text().strip(), self.maquina.text().strip()
        super().accept()
