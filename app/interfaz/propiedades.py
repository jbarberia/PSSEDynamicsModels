"""Ventana de propiedades de un componente."""
import re

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (QComboBox, QCompleter, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                             QPushButton, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from ..catalogo import CLASES, ENTRADAS, SALIDAS, lista
from ..nucleo import ErrorExpresion, FilaCon, traducir
from ..nucleo.expresiones import constante, nombres_param, puntos
from ..fortran.propio import RESERVADOS
from .codigo import Codigo
from .planilla import Tabla

NOMBRES = {"SI": "Sí", "NO": "No", "E*SE": "E · SE(E)", "SE": "SE(E)", "CUADRATICA": "Cuadrática: B (E − A)² / E",
           "EXPONENCIAL": "Exponencial: A e^(B E)", "POTENCIA": "Potencia: A E^B", "MANTIENE": "Mantiene el valor del extremo",
           "EXTRAPOLA": "Sigue con la pendiente del último tramo", "AUTO": "Lo que corresponde: MODE 3, o T-ENTRY en un relé",
           "MODE2": "MODE 2: derivadas, con la red resuelta (sin maniobras)", "MODE3": "MODE 3: salidas, antes de resolver la red",
           "TENTRY": "T-ENTRY: apenas resuelta la red (relés)"}
AYUDA_CODIGO = {
    "CALCULO": "Da las salidas a partir de las entradas, las memorias y los datos. Corre en MODE 2 y MODE 3.",
    "INICIO": "Una sola vez, en MODE 1. Poner acá el valor inicial de las memorias.",
    "PASO": "Una vez por paso. Es la única parte que cambia las memorias y que puede maniobrar. Se pueden pegar líneas "
            "BAT_DIST_MACHINE_TRIP, BAT_DIST_BRANCH_TRIP y BAT_DIST_BUS_TRIP, también con un IF (…) adelante.",
    "INVERSA": "Opcional. En MODE 1, da las entradas cuando lo que se conoce es la salida.",
    "SUBPROGRAMAS": "Subrutinas y funciones completas, para llamar desde las otras partes."}


class EditorCodigo(Codigo):
    """Se usa como un QLineEdit."""
    cambio = pyqtSignal(str)

    def __init__(self, texto):
        super().__init__()
        self.setReadOnly(False)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 3)
        self.setPlainText(texto)
        self.textChanged.connect(lambda: self.cambio.emit(self.text()))

    def text(self):
        return self.toPlainText()

    def setText(self, t):
        self.setPlainText(t)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Tab:
            self.insertPlainText("   ")
        else:
            super().keyPressEvent(e)


class Puntos(QWidget):
    """Tabla de X e Y. Se usa como un QLineEdit: el texto es «x,y; x,y». Copia y pega con Excel."""
    textChanged = pyqtSignal(str)

    def __init__(self, texto):
        super().__init__()
        self.tabla = Tabla(["X", "Y"])
        self.tabla.setMinimumHeight(190)
        self.tabla.setColumnWidth(0, 130)
        self.tabla.itemChanged.connect(self._cambio)
        self.tabla.pegado.connect(self.pegar)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.tabla)
        self.setText(texto)

    def _celda(self, f, c):
        i = self.tabla.item(f, c)
        return i.text().strip() if i else ""

    def filas(self):
        return [q for q in ([self._celda(f, 0), self._celda(f, 1)] for f in range(self.tabla.rowCount())) if any(q)]

    def text(self):
        return "; ".join(",".join(q) for q in self.filas())

    def setText(self, t):
        self.poner([[x.strip() for x in q.split(",")][:2] for q in t.split(";") if q.strip()])

    def poner(self, filas):
        """Siempre queda un renglón vacío para seguir cargando."""
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(len(filas) + 1)
        for f in range(len(filas) + 1):
            q = (filas[f] if f < len(filas) else []) + ["", ""]
            for c in (0, 1):
                self.tabla.setItem(f, c, QTableWidgetItem(q[c]))
        self.tabla.blockSignals(False)
        self.textChanged.emit(self.text())

    def _cambio(self, i):
        if i.row() == self.tabla.rowCount() - 1 and i.text().strip():
            self.tabla.blockSignals(True)
            self.tabla.setRowCount(self.tabla.rowCount() + 1)
            self.tabla.blockSignals(False)
        self.textChanged.emit(self.text())

    def pegar(self, f, _, datos):
        c = max(0, self.tabla.currentColumn()) if max(map(len, datos)) == 1 else 0
        filas = [[self._celda(k, 0), self._celda(k, 1)] for k in range(self.tabla.rowCount())]
        filas += [["", ""] for _ in range(f + len(datos) - len(filas))]
        for k, q in enumerate(datos):
            for j, x in enumerate(q[:2 - c]):
                filas[f + k][c + j] = x.strip().replace(",", ".")
        self.poner([q for q in filas if any(q)])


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
        self.abrir = False                 # True: además de aceptar, abrir el interior del bloque
        partes = QTabWidget()
        nombres = [x.nombre for x in doc.con + doc.icon]
        for p in self.c.bloque.parametros:
            v = self.c.params[p.nombre]
            caja = None
            if p.clase == "codigo":
                w = self.campos[p.nombre] = self.filas[p.nombre] = EditorCodigo(v)
                w.cambio.connect(self._mira)
                hoja = QWidget()
                h = QVBoxLayout(hoja)
                t = QLabel(AYUDA_CODIGO[p.nombre])
                t.setWordWrap(True)
                h.addWidget(t)
                h.addWidget(w, 1)
                partes.addTab(hoja, p.descripcion)
                continue
            if p.clase in ("opcion", "icon"):
                w = QComboBox()
                des = {"ENTRADA": ENTRADAS, "SALIDA": SALIDAS}.get(self.c.tipo, {})
                ops = p.opciones if p.clase == "opcion" else [x.nombre for x in doc.icon]
                for o in ops:
                    w.addItem("%s: %s" % (o, des[o].descripcion) if o in des else NOMBRES.get(o, o), o)
                w.setCurrentIndex(w.findData(v))
                w.currentIndexChanged.connect(self._mira)
                if p.clase == "icon" and not doc.icon:
                    w.setPlaceholderText("La planilla no tiene ICON")
            else:
                w = Puntos(v) if p.clase == "puntos" else QLineEdit(v)
                w.textChanged.connect(self._mira)
                if p.clase in ("expresion", "puntos"):
                    if p.clase == "expresion":
                        w.setCompleter(QCompleter(nombres, w))
                        w.completer().setCaseSensitivity(Qt.CaseInsensitive)
                    b = QPushButton("Pasar a CON")
                    b.setToolTip("Crea un CON con cada valor y lo pone en su lugar")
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
        if partes.count():
            llenas = [i for i, k in enumerate(k for k in self.campos if k in AYUDA_CODIGO) if self.campos[k].text().strip()]
            for i in llenas:
                partes.setTabText(i, partes.tabText(i) + " •")          # con código
            partes.setCurrentIndex(llenas[0] if len(llenas) == 1 else next((i for i in llenas if i != 1), 0))
            f.addRow(partes)
            partes.setMinimumHeight(300)
            self.resize(760, 680)
            t = QLabel("Se pueden usar las entradas, salidas y memorias, los CON e ICON por su nombre, y TIEMPO, DT, BARRA y MAQUINA. "
                       "CALL AVISA('texto') escribe en el registro.")
            t.setWordWrap(True)
            f.addRow(t)
        else:
            partes.deleteLater()
        self.nuevos = {}              # CON que se crean al aceptar: nombre -> (valor, descripción)
        self.nota = QLabel()
        self.nota.setWordWrap(True)
        f.addRow(self.nota)
        b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        b.button(QDialogButtonBox.Ok).setText("Aceptar")
        b.button(QDialogButtonBox.Cancel).setText("Cancelar")
        b.accepted.connect(self.accept)
        b.rejected.connect(self.reject)
        if self.c.definido:
            x = b.addButton("Abrir el bloque", QDialogButtonBox.ActionRole)
            x.setAutoDefault(False)
            x.clicked.connect(self._abrir)
        f.addRow(b)
        self.nombre.textChanged.connect(self._mira)
        self._mira()

    def valor(self, n):
        w = self.campos[n]
        return (w.currentData() or "") if isinstance(w, QComboBox) else w.text().strip()

    def _a_con(self, n):
        w = self.campos[n]
        if isinstance(w, Puntos):
            w.poner([[self._con("%s%d" % (e, k + 1), x, "Punto %d, %s," % (k + 1, e)) for e, x in zip("XY", q)]
                     for k, q in enumerate(w.filas())])
        else:
            w.setText(self._con(n, self.valor(n), next(p.descripcion for p in self.c.bloque.parametros if p.nombre == n)))

    def _con(self, n, texto, des):
        """Nombre del CON nuevo con ese valor, o el mismo texto si no es un número."""
        v = constante(texto) if texto else None
        if v is None:
            return texto
        base = re.sub(r"\W", "", "%s_%s" % (n, self.nombre.text().strip().upper()))
        hay, nombre, i = {x.nombre for x in self.doc.con + self.doc.icon} | set(self.nuevos), base, 2
        while nombre in hay:
            nombre, i = "%s_%d" % (base, i), i + 1
        self.nuevos[nombre] = (texto if _numero(texto) else repr(v), "%s de %s" % (des, self.nombre.text().strip().upper()))
        return nombre

    def _abrir(self):
        self.abrir = True
        self.accept()
        self.abrir = self.result() == QDialog.Accepted

    def _faltan(self):
        hay = {x.nombre for x in self.doc.con + self.doc.icon}
        r = []
        for p in self.c.bloque.parametros:
            if p.clase in ("expresion", "puntos") and self.filas[p.nombre].isEnabled():
                r += [n for n in sorted(nombres_param(p, self.valor(p.nombre)), key=_orden) if n not in hay and n not in r]
        return r

    def _error(self):
        for p in self.c.bloque.parametros:
            if p.clase in ("expresion", "puntos") and self.filas[p.nombre].isEnabled():
                v = self.valor(p.nombre)
                try:
                    for x in [y for q in puntos(v) for y in q] if p.clase == "puntos" else [v]:
                        traducir(x, lambda n: "X")
                except ErrorExpresion as e:
                    return "%s: %s" % (p.descripcion, e)
            elif p.clase == "nombres":
                for n in lista(self.valor(p.nombre)):
                    if not re.match(r"[A-Z][A-Z0-9_]*\Z", n) or n in RESERVADOS:
                        return "%s: «%s» no se puede usar como nombre" % (p.descripcion.split(",")[0], n)
        return ""

    def _mira(self, *_):
        if self.c.bloque.limitable:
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
                p.clase in ("expresion", "puntos") for p in self.c.bloque.parametros) else ""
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
            if p.clase == "codigo":
                self.c.params[n] = self.campos[n].text().rstrip()
                continue
            if p.clase == "nombres":
                v = ", ".join(lista(v))
            self.c.params[n] = v.replace(" ", "") if p.nombre in ("SIGNOS", "ENTRADAS") and p.clase == "texto" else v.upper() if p.clase in ("expresion", "puntos") else v
        for n in faltan:
            v, d = self.nuevos.get(n, ("0.0", ""))
            self.doc.con.append(FilaCon(n, v, "", d))
        super().accept()


def _orden(n):
    """X1, Y1, X2, Y2... y no X1, X10, X2."""
    m = re.match(r"([XY])(\d+)(_.*)\Z", n)
    return (1, m.group(3), int(m.group(2)), m.group(1)) if m else (0, n, 0, "")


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
