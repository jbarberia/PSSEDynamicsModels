"""Planillas de CON, ICON y VAR. Copian y pegan con Excel (columnas separadas por tabulaciones)."""
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QKeySequence
from PyQt5.QtWidgets import (QAbstractItemView, QApplication, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
                             QTableWidgetItem, QVBoxLayout, QWidget)

from ..nucleo import FilaCon, FilaIcon
from ..nucleo.documento import NOMBRE
from ..nucleo.expresiones import texto_de, valor_icon

GRIS = QColor("#f0f2f5")
AYUDA_ICON = "Un número entero, o un texto de hasta 12 caracteres. Un texto que es un número va entre comillas: '1' es un identificador, 1 es un entero."


class Tabla(QTableWidget):
    pegado = pyqtSignal(int, int, list)

    def __init__(self, columnas):
        super().__init__(0, len(columnas))
        self.setHorizontalHeaderLabels(columnas)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(24)
        self.horizontalHeader().setSectionResizeMode(len(columnas) - 1, QHeaderView.Stretch)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setAlternatingRowColors(True)

    def keyPressEvent(self, e):
        if e.matches(QKeySequence.Copy):
            self.copiar()
        elif e.matches(QKeySequence.Paste):
            t = QApplication.clipboard().text()
            if t:
                f = max(0, self.currentRow())
                self.pegado.emit(f, max(1, self.currentColumn()), [x.split("\t") for x in t.rstrip("\n").splitlines()])
        else:
            super().keyPressEvent(e)

    def copiar(self):
        r = self.selectedRanges()
        if r:
            r = r[0]
            QApplication.clipboard().setText("\n".join(
                "\t".join(self.item(f, c).text() if self.item(f, c) else "" for c in range(r.leftColumn(), r.rightColumn() + 1))
                for f in range(r.topRow(), r.bottomRow() + 1)))


class Planilla(QWidget):
    """CON o ICON. La fila es la posición: la primera es J (o M), la segunda J+1, ..."""
    editado = pyqtSignal()
    problema = pyqtSignal(str)

    def __init__(self, clase, documento):
        super().__init__()
        self.clase, self._doc = clase, documento
        self.campos = ["nombre", "valor", "unidad", "descripcion"] if clase == "CON" else ["nombre", "valor", "descripcion"]
        self.tabla = Tabla(["Posición", "Nombre", "Valor"] + (["Unidad"] if clase == "CON" else []) + ["Descripción"])
        self.tabla.setColumnWidth(0, 70)
        self.tabla.setColumnWidth(1, 120)
        self.tabla.setColumnWidth(2, 110)
        self.tabla.itemChanged.connect(self._cambio)
        self.tabla.pegado.connect(self.pegar)
        if clase == "ICON":
            self.tabla.horizontalHeaderItem(2).setToolTip(AYUDA_ICON)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 6, 8, 6)
        h = QHBoxLayout()
        t = self.rotulo = QLabel("<b>%s</b>" % clase)
        h.addWidget(t)
        h.addStretch()
        for texto, f in (("Agregar", self.agregar), ("Quitar", self.quitar), ("Subir", lambda: self.correr(-1)),
                         ("Bajar", lambda: self.correr(1))):
            b = QPushButton(texto)
            b.clicked.connect(lambda _, g=f: g())
            h.addWidget(b)
        v.addLayout(h)
        v.addWidget(self.tabla)

    def rotular(self, t):
        self.rotulo.setText("<b>%s</b>" % t)
        self.tabla.setHorizontalHeaderItem(2, QTableWidgetItem("Por defecto"))
        self.tabla.setColumnHidden(0, True)

    @property
    def filas(self):
        return self._doc().con if self.clase == "CON" else self._doc().icon

    def cargar(self):
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(len(self.filas))
        letra = "J" if self.clase == "CON" else "M"
        for f, x in enumerate(self.filas):
            pos = QTableWidgetItem(letra + ("+%d" % f if f else ""))
            pos.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
            pos.setBackground(GRIS)
            self.tabla.setItem(f, 0, pos)
            for c, campo in enumerate(self.campos):
                self.tabla.setItem(f, c + 1, QTableWidgetItem(getattr(x, campo)))
        self.tabla.blockSignals(False)

    def _nombre_nuevo(self):
        hay = {f.nombre for f in self._doc().con + self._doc().icon}
        n, base = 1, "P" if self.clase == "CON" else "N"
        while "%s%d" % (base, n) in hay:
            n += 1
        return "%s%d" % (base, n)

    def agregar(self):
        f = self.tabla.currentRow() + 1 or len(self.filas)
        self.filas.insert(f, (FilaCon if self.clase == "CON" else FilaIcon)(self._nombre_nuevo()))
        self._listo(f)

    def quitar(self):
        fs = sorted({i.row() for i in self.tabla.selectedIndexes()}, reverse=True)
        for f in fs:
            del self.filas[f]
        if fs:
            self._listo(min(fs[-1], len(self.filas) - 1))

    def correr(self, d):
        f = self.tabla.currentRow()
        if f >= 0 and 0 <= f + d < len(self.filas):
            self.filas[f], self.filas[f + d] = self.filas[f + d], self.filas[f]
            self._listo(f + d)

    def _listo(self, fila):
        self.cargar()
        if fila >= 0:
            self.tabla.setCurrentCell(fila, 1)
        self.editado.emit()

    def _cambio(self, item):
        try:
            self.escribir(item.row(), item.column(), item.text())
        except ValueError as e:
            self.problema.emit(str(e))
        self.cargar()
        self.editado.emit()

    def escribir(self, f, c, texto):
        campo, x, texto = self.campos[c - 1], self.filas[f], texto.strip()
        if campo == "nombre":
            self._doc().renombrar_fila(x, texto)
        elif campo == "valor":
            x.valor = self._valor(x, texto)
        else:
            setattr(x, campo, texto)

    def _valor(self, x, texto):
        numero = texto.replace(",", ".") if "." not in texto else texto
        try:
            float(numero)
        except ValueError:
            if self.clase == "CON" or not texto:
                raise ValueError("%s: «%s» no es un número%s" % (x.nombre, texto, "" if self.clase == "CON" else " entero ni un texto"))
            texto = "'%s'" % (texto if texto_de(texto) is None else texto_de(texto))
            try:
                valor_icon(texto)
            except ValueError:
                raise ValueError("%s: un texto va de 1 a 12 caracteres, sin acentos ni comillas" % x.nombre)
            return texto
        if self.clase == "ICON":
            try:
                int(numero)
            except ValueError:
                raise ValueError("%s: «%s» no es un número entero" % (x.nombre, texto))
        return numero

    def pegar(self, f, c, datos):
        malos = []
        if c == 1 and all(len(x) > 1 for x in datos):
            return self._pegar_filas(f, datos)
        for i, fila in enumerate(datos):
            if f + i >= len(self.filas):
                self.filas.append((FilaCon if self.clase == "CON" else FilaIcon)(self._nombre_nuevo()))
            for j, t in enumerate(fila):
                if c + j > len(self.campos):
                    break
                if self.campos[c + j - 1] == "nombre" and not NOMBRE.match(t.strip().upper()):
                    malos.append("nombre no válido «%s»" % t)
                    continue
                try:
                    self.escribir(f + i, c + j, t)
                except ValueError as e:
                    malos.append(str(e))
        if malos:
            self.problema.emit("No se pegó: " + "; ".join(malos[:4]))
        self._listo(f)


    def _pegar_filas(self, f, datos):
        """Filas completas: se reconocen por el nombre. Las que ya existen se actualizan y toman el orden pegado."""
        doc, malos, f = self._doc(), [], min(f, len(self.filas))
        otras = {x.nombre for x in (doc.icon if self.clase == "CON" else doc.con)}
        for fila in datos:
            n = fila[0].strip().upper()
            if not NOMBRE.match(n) or n in otras:
                malos.append("«%s» no es un nombre válido o está en la otra planilla" % fila[0])
                continue
            i = next((k for k, x in enumerate(self.filas) if x.nombre == n), None)
            if i is None:
                x = (FilaCon if self.clase == "CON" else FilaIcon)(n)
            else:
                x = self.filas.pop(i)
                f -= i < f
            self.filas.insert(f, x)
            for j, t in enumerate(fila[1:len(self.campos)]):
                try:
                    self.escribir(f, j + 2, t)
                except ValueError as e:
                    malos.append(str(e))
            f += 1
        if malos:
            self.problema.emit("No se pegó: " + "; ".join(malos[:4]))
        self._listo(f - 1)


class Variables(QWidget):
    """VAR registradas con scopes y referencias, y STATE asignados."""
    editado = pyqtSignal()
    ir_a = pyqtSignal(str)

    def __init__(self, documento):
        super().__init__()
        self._doc = documento
        self.var = Tabla(["Posición", "Componente", "Descripción"])
        self.var.itemChanged.connect(self._cambio)
        self.estado = Tabla(["Posición", "Componente", "Descripción"])
        self.estado.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for t in (self.var, self.estado):
            t.setColumnWidth(1, 150)
            t.cellDoubleClicked.connect(lambda f, c, t=t: self.ir_a.emit(t.item(f, 1).text()) if c == 1 else None)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 6, 8, 6)
        for titulo, tabla in (("VAR (scopes y referencias propias)", self.var), ("STATE", self.estado)):
            v = QVBoxLayout()
            b = QHBoxLayout()
            b.addWidget(QLabel("<b>%s</b>" % titulo))
            b.addStretch()
            if tabla is self.var:
                for texto, d in (("Subir", -1), ("Bajar", 1)):
                    x = QPushButton(texto)
                    x.clicked.connect(lambda _, d=d: self.correr(d))
                    b.addWidget(x)
            v.addLayout(b)
            v.addWidget(tabla)
            h.addLayout(v)

    def cargar(self):
        doc = self._doc()
        de = {n: (des, id) for n, des, id in doc.variables()}
        for tabla, letra, filas in ((self.var, "L", [(i, de[i][0]) for i in doc.orden_var]),
                                    (self.estado, "K", [(i, d) for i, _, d in doc.estados()])):
            tabla.blockSignals(True)
            tabla.setRowCount(len(filas))
            for f, x in enumerate(filas):
                for c, t in enumerate((letra + ("+%d" % f if f else ""),) + x):
                    it = QTableWidgetItem(t)
                    if c < 2 or (tabla is self.var and x[0] not in doc.componentes):      # lo de adentro de un bloque se edita ahí
                        it.setFlags(Qt.ItemIsSelectable | Qt.ItemIsEnabled)
                        it.setBackground(GRIS)
                    tabla.setItem(f, c, it)
            tabla.blockSignals(False)

    def _cambio(self, it):
        c = self._doc().componentes.get(self.var.item(it.row(), 1).text())
        if c:
            c.params["DESCRIPCION"] = it.text().strip()
            self.editado.emit()

    def correr(self, d):
        o, f = self._doc().orden_var, self.var.currentRow()
        if f >= 0 and 0 <= f + d < len(o):
            o[f], o[f + d] = o[f + d], o[f]
            self.cargar()
            self.var.setCurrentCell(f + d, 2)
            self.editado.emit()
