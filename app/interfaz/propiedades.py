"""Ventana de propiedades de un componente."""
import re

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (QComboBox, QCompleter, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                             QPlainTextEdit, QPushButton, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from ..catalogo import CAMPOS, CLASES, ENTRADAS, EQUIPOS, NOTAS, SALIDAS, de_clase, lista
from ..nucleo import ErrorExpresion, FilaCon, traducir
from ..nucleo.expresiones import constante, nombres_param, puntos, texto_de
from ..fortran.propio import RESERVADOS
from .codigo import Codigo
from .dibujo import alto_nota
from .planilla import Tabla

NOMBRES = {"SI": "Sí", "NO": "No", "E*SE": "E · SE(E)", "SE": "SE(E)", "CUADRATICA": "Cuadrática: B (E − A)² / E",
           "EXPONENCIAL": "Exponencial: A e^(B E)", "POTENCIA": "Potencia: A E^B", "MANTIENE": "Mantiene el valor del extremo",
           "EXTRAPOLA": "Sigue con la pendiente del último tramo", "AUTO": "Lo que corresponde: MODE 3, o T-ENTRY en un relé",
           "MODE2": "MODE 2: derivadas, con la red resuelta (sin maniobras)", "MODE3": "MODE 3: salidas, antes de resolver la red",
           "TENTRY": "T-ENTRY: apenas resuelta la red (relés)"}
PROPIOS = {                                # textos que dependen del bloque
    "ENTRADA": {"AUTO": "Lo que corresponde a la señal", "MIDE": "Se toma el valor de PSSE",
                "DESPEJA": "Se despeja del diagrama y se escribe en PSSE"},
    "SALIDA": {"AUTO": "Lo que corresponde a la señal", "PSSE": "Se parte del valor de PSSE y se despeja hacia atrás",
               "DIAGRAMA": "Sale del diagrama"},
    "TIMER": {"TON": "TON: Q se pone cuando SET lleva PT segundos seguidos", "TOF": "TOF: Q sigue a SET y se apaga PT segundos después",
              "TP": "TP: al subir SET, Q da un pulso de PT segundos", "TONR": "TONR: suma el tiempo con SET puesto; se borra con RESET",
              "PULSO": "SET/RESET: un pulso en SET arranca la cuenta, y sólo RESET la para"},
    "NOTA": {"AMARILLO": "Amarillo", "VERDE": "Verde", "CELESTE": "Celeste", "ROSA": "Rosa", "GRIS": "Gris"},
    "CONSTANTE": {"AUTO": "Lo que es: un ICON, entero o texto; lo demás, real", "REAL": "Real", "ENTERO": "Entero"},
    "A_ENTERO": {"REDONDEA": "Redondea al más cercano", "TRUNCA": "Saca los decimales", "ABAJO": "Al entero de abajo", "ARRIBA": "Al entero de arriba"},
    "MENSAJE": {"SUBE": "Una vez, cuando ACTIVA pasa a 1", "CAMBIA": "Cada vez que ACTIVA cambia", "MIENTRAS": "En todos los pasos con ACTIVA en 1"},
    "BARRA": {"TENSION": "Tensión (pu)", "FRECUENCIA": "Desvío de frecuencia (pu)", "ANGULO": "Ángulo (grados)"},
    "RAMA": {"P": "Potencia activa (MW)", "Q": "Potencia reactiva (Mvar)", "S": "Potencia aparente (MVA)", "I": "Corriente (pu)",
             "R": "Resistencia aparente (pu)", "X": "Reactancia aparente (pu)"}}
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


class TextoNota(QPlainTextEdit):
    """Texto de una nota. Se usa como un QLineEdit; Ctrl+Enter acepta."""

    def __init__(self, texto):
        super().__init__(texto)
        self.setMinimumHeight(140)
        self.selectAll()

    def text(self):
        return self.toPlainText()

    def setText(self, t):
        self.setPlainText(t)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and e.modifiers() & Qt.ControlModifier:
            self.window().accept()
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
        if self.c.tipo == "NOTA":
            self.nombre.setParent(self)
            self.nombre.hide()
            self.setWindowTitle("Nota")
        else:
            f.addRow("Nombre", self.nombre)
        self.campos, self.filas = {}, {}
        self.abrir = False                 # True: además de aceptar, abrir el interior del bloque
        partes = QTabWidget()
        nombres = [x.nombre for x in doc.con + doc.icon + doc.icon_propios()]
        for p in self.c.bloque.parametros:
            v = self.c.params[p.nombre]
            caja = None
            if p.clase == "oculto":
                continue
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
                ops = p.opciones if p.clase == "opcion" else [x.nombre for x in doc.icon + doc.icon_propios()]
                if p.nombre == "SENAL" and de_clase(self.c.tipo, doc.clase):         # sólo las de la clase del modelo
                    ops = de_clase(self.c.tipo, doc.clase)
                    ops += [] if v in ops else [v]
                    if v not in de_clase(self.c.tipo, doc.clase):
                        des = dict(des, **{v: des[v]._replace(descripcion=des[v].descripcion + " — no corresponde a esta clase")})
                for o in ops:
                    w.addItem("%s: %s" % (o, des[o].descripcion) if o in des else PROPIOS.get(self.c.tipo, {}).get(o) or NOMBRES.get(o, o), o)
                w.setCurrentIndex(w.findData(v))
                w.currentIndexChanged.connect(self._mira)
                if p.clase == "icon" and not w.count():
                    w.setPlaceholderText("La planilla no tiene ICON")
            else:
                w = Puntos(v) if p.clase == "puntos" else TextoNota(v) if p.clase == "nota" else QLineEdit(v)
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
                       "CALL AVISA('texto') escribe en el registro. Los comentarios van con !.")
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
        if self.c.tipo == "NOTA":
            self.campos["TEXTO"].setFocus()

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
        hay = {x.nombre for x in self.doc.con + self.doc.icon + self.doc.icon_propios()}
        r = []
        for p in self.c.bloque.parametros:
            if p.clase in ("expresion", "puntos") and self.filas[p.nombre].isEnabled():
                r += [n for n in sorted(nombres_param(p, self.valor(p.nombre)), key=_orden) if n not in hay and n not in r]
        return r

    def _error(self):
        for p in self.c.bloque.parametros:
            if p.clase in ("expresion", "puntos") and self.filas[p.nombre].isEnabled():
                v = self.valor(p.nombre)
                if self.c.tipo == "CONSTANTE" and texto_de(v) is not None:
                    continue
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
        if self.c.tipo == "NOTA":          # si el texto no entra, la nota crece
            self.c.params["ALTO"] = str(max(int(self.c.params["ALTO"]), alto_nota(self.c)))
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
        self.clase.setMaxVisibleItems(30)
        grupo = None
        for k, c in CLASES.items():
            if c.grupo != grupo:                   # título, no se puede elegir
                grupo = c.grupo
                self.clase.addItem(grupo.upper())
                i = self.clase.model().item(self.clase.count() - 1)
                i.setFlags(Qt.NoItemFlags)
            self.clase.addItem("   %s (IC=%d)" % (c.descripcion, c.ic), k)
        self.clase.setCurrentIndex(self.clase.findData(doc.clase))
        for t, w in (("Nombre de la subrutina", self.nombre), ("Descripción", self.descripcion), ("Clase", self.clase)):
            f.addRow(t, w)
        self.aviso = QLabel()
        self.aviso.setWordWrap(True)
        self.aviso.setStyleSheet("color:#8a5a00")
        f.addRow(self.aviso)
        f.addRow(QLabel("Dónde se conecta (para el .dyr):"))
        self.usar = QLabel()
        self.usar.setWordWrap(True)
        self.campos, self.rotulos = {}, {}
        for k, c in CAMPOS.items():
            self.campos[k], self.rotulos[k] = QLineEdit(doc.lugar[k]), QLabel(c.titulo)
            f.addRow(self.rotulos[k], self.campos[k])
        f.addRow(self.usar)
        self.nota = QLabel()
        self.nota.setWordWrap(True)
        f.addRow(self.nota)
        b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        b.button(QDialogButtonBox.Ok).setText("Aceptar")
        b.button(QDialogButtonBox.Cancel).setText("Cancelar")
        b.accepted.connect(self.accept)
        b.rejected.connect(self.reject)
        f.addRow(b)
        self.clase.currentIndexChanged.connect(self._mira)
        self._mira()

    def _usados(self):
        return EQUIPOS[CLASES[self.clase.currentData()].equipo].campos

    def _mira(self, *_):
        """Muestra sólo los datos que lleva el registro de esa clase."""
        for k in self.campos:
            for w in (self.campos[k], self.rotulos[k]):
                w.setVisible(k in self._usados())
        q = EQUIPOS[CLASES[self.clase.currentData()].equipo].propios
        self.usar.setText("Los bloques los pueden usar como %s: no hace falta cargarlos otra vez en la planilla." % ", ".join("EQ_" + k for k in q))
        self.usar.setVisible(bool(q))
        t = NOTAS.get(self.clase.currentData(), "")
        self.aviso.setText(t)
        self.aviso.setVisible(bool(t))
        self.adjustSize()

    @staticmethod
    def _mal(k, v):
        """Qué tiene de malo ese valor, o nada."""
        c = CAMPOS[k]
        if c.clase == "barra":
            return "" if re.match(r"[1-9]\d{0,5}\Z", v) else "%s: es un número, de 1 a 999999" % c.titulo
        if c.clase == "id":
            return "" if re.match(r"[A-Za-z0-9]{1,2}\Z", v) else "%s: son uno o dos caracteres" % c.titulo
        if c.clase == "nombre":
            return "" if re.match(r"[^'\"/]{1,12}\Z", v) else "%s: son de 1 a 12 caracteres, sin comillas ni barras" % c.titulo
        a, z = (int(x) for x in c.clase.split()[1::2])
        return "" if v.isdigit() and a <= int(v) <= z else "%s: va %s" % (c.titulo.split(" (")[0], c.clase)

    def accept(self):
        n = self.nombre.text().strip().upper()
        mal = "" if re.match(r"[A-Z][A-Z0-9_]*\Z", n) else "El nombre lleva letras, números y _, y empieza con letra"
        v = {k: self.campos[k].text().strip() for k in self._usados()}
        mal = mal or next((m for m in (self._mal(k, x) for k, x in v.items()) if m), "")
        if mal:
            self.nota.setText("<b style='color:#c62828'>%s</b>" % mal)
            return
        d = self.doc
        d.nombre, d.descripcion, d.clase = n, self.descripcion.text().strip(), self.clase.currentData()
        d.lugar.update(v)
        super().accept()
