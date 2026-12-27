"""Página de un modelo: el lienzo y, abajo, las pestañas de planilla, variables, Fortran y DYR."""
import os
import sys

from PyQt5.QtCore import QProcess, Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                             QSplitter, QTabWidget, QVBoxLayout, QWidget)

from ..catalogo import CLASES
from ..fortran import generar
from ..nucleo import Documento, Historial, Mensaje
from ..nucleo.expresiones import nombres_param
from .codigo import Codigo
from .lienzo import Lienzo
from .planilla import Planilla, Variables
from .pruebas import Pruebas
from .propiedades import DatosModelo, Propiedades


class Pagina(QWidget):
    titulo_cambiado = pyqtSignal()
    aviso = pyqtSignal(str)
    abrir_bloque = pyqtSignal(str)
    recargado = pyqtSignal()               # cambió algo que pueden mostrar las pestañas de sus bloques

    def __init__(self, doc, ruta=None):
        super().__init__()
        self.doc, self.ruta = doc, ruta
        self.historial = Historial(doc)
        self.resultado = None
        self.proceso = None

        self.lienzo = Lienzo(doc)
        self.con, self.icon = Planilla("CON", lambda: self.doc), Planilla("ICON", lambda: self.doc)
        self.variables = Variables(lambda: self.doc)
        self.fortran, self.dyr = Codigo(), Codigo(False)

        self.pruebas = Pruebas(self)

        datos = QSplitter()
        datos.addWidget(self.con)
        datos.addWidget(self.icon)
        datos.setSizes([640, 400])

        self.encabezado = QLabel()
        self.version = QComboBox()
        for v in (36, 34):
            self.version.addItem("PSSE %d" % v, v)
        self.version.setCurrentIndex(self.version.findData(doc.psse))
        self.version.currentIndexChanged.connect(self._version)
        arriba = QWidget()
        arriba.setObjectName("encabezado")
        h = QHBoxLayout(arriba)
        h.setContentsMargins(10, 4, 8, 4)
        h.addWidget(self.encabezado)
        h.addStretch()
        h.addWidget(QLabel("Código para"))
        h.addWidget(self.version)
        for t, f in (("Datos del modelo…", self.editar_datos), ("Exportar .f90 y .dyr…", self.exportar),
                     ("Compilar DLL…", self.compilar)):
            b = QPushButton(t)
            b.clicked.connect(lambda _, g=f: g())
            h.addWidget(b)
            if f == self.compilar:
                self.boton_dll = b

        self.sub = QTabWidget()
        self.sub.setTabPosition(QTabWidget.South)
        self.sub.setDocumentMode(True)
        for t, w in (("Diagrama", self.lienzo), ("CON e ICON", datos), ("VAR y STATE", self.variables), ("Fortran", self.fortran),
                     ("DYR", self.dyr), ("Pruebas", self.pruebas)):
            self.sub.addTab(w, t)

        self.mensajes = QListWidget()
        self.mensajes.itemClicked.connect(self._ir)
        div = QSplitter(Qt.Vertical)
        div.addWidget(self.sub)
        div.addWidget(self.mensajes)
        div.setStretchFactor(0, 1)
        div.setSizes([700, 90])
        div.setChildrenCollapsible(False)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(arriba)
        v.addWidget(div)

        self.lienzo.editado.connect(self.cambio)
        self.lienzo.abrir_propiedades.connect(self.propiedades)
        self.lienzo.aviso.connect(self.aviso)
        self.lienzo.abrir_bloque.connect(self.abrir_bloque)
        for w in (self.con, self.icon, self.variables):
            w.editado.connect(self.cambio)
        for w in (self.con, self.icon):
            w.problema.connect(lambda t: QMessageBox.warning(self, "Planilla", t))
        self.variables.ir_a.connect(self.ir_a)
        self._demora = QTimer(self)
        self._demora.setSingleShot(True)
        self._demora.setInterval(120)
        self._demora.timeout.connect(self.regenerar)
        self._cargar()

    # ---- cambios -----------------------------------------------------------------------------------------------------
    def cambio(self):
        """Todo lo que modifica el documento termina acá."""
        self.doc.ordenar_var()
        self.historial.registrar(self.doc)
        self.titulo_cambiado.emit()
        self._demora.start()
        self.recargado.emit()

    def _cargar(self):
        self.version.blockSignals(True)
        self.version.setCurrentIndex(self.version.findData(self.doc.psse))
        self.version.blockSignals(False)
        self.lienzo.poner(self.doc)
        self.con.cargar()
        self.icon.cargar()
        self.regenerar()
        self.titulo_cambiado.emit()
        self.recargado.emit()

    def regenerar(self):
        self._demora.stop()
        d = self.doc
        self.resultado = r = generar(d, d.psse)
        errores = [m for m in r.mensajes if m.nivel == "error"]
        self.fortran.poner(r.codigo or "! No se genera el código hasta corregir:\n" + "".join("!   %s\n" % m.texto for m in errores))
        self.dyr.poner(r.dyr)
        self.lienzo.con_error = {m.id for m in errores if m.id}
        self.lienzo.redibujar()
        self.variables.cargar()
        self.pruebas.actualizar()
        self.con.cargar()
        self.icon.cargar()
        self.encabezado.setText("<b>%s</b> &nbsp; %s &nbsp; <span style='color:#5d6b7e'>%d CON, %d ICON, %d STATE, %d VAR</span>" % (
            d.nombre, CLASES[d.clase].descripcion, len(d.con), len(d.icon), len(d.estados()), len(d.orden_var)))
        self.mensajes.clear()
        for m in sorted(r.mensajes, key=lambda m: m.nivel != "error"):
            it = QListWidgetItem(("Error: " if m.nivel == "error" else "Aviso: ") + m.texto)
            it.setForeground(Qt.darkRed if m.nivel == "error" else Qt.darkYellow)
            it.setData(Qt.UserRole, m.id)
            self.mensajes.addItem(it)
        if not r.mensajes:
            self.mensajes.addItem("Sin errores: el código está listo")

    def mover_historial(self, paso):
        if self.historial.puede_deshacer if paso < 0 else self.historial.puede_rehacer:
            self.doc = self.historial.mover(paso)
            self._cargar()

    def _ir(self, it):
        if it.data(Qt.UserRole):
            self.ir_a(it.data(Qt.UserRole))

    def ir_a(self, id):
        self.sub.setCurrentWidget(self.lienzo)
        self.lienzo.mostrar(id)

    def _version(self):
        self.doc.psse = self.version.currentData()
        self.cambio()

    # ---- ventanas ----------------------------------------------------------------------------------------------------
    def propiedades(self, id):
        d = Propiedades(self.doc, id, self)
        if d.exec_():
            self.lienzo.elegidos = {d.c.id}
            self.cambio()
            self.regenerar()
            if d.abrir:
                self.abrir_bloque.emit(d.c.tipo[1:])

    def editar_datos(self):
        if DatosModelo(self.doc, self).exec_():
            self.cambio()
            self.regenerar()

    # ---- archivos ----------------------------------------------------------------------------------------------------
    @property
    def titulo(self):
        return self.doc.nombre + (" *" if self.historial.modificado else "")

    def guardar(self, como=False):
        ruta = self.ruta
        if como or not ruta:
            ruta, _ = QFileDialog.getSaveFileName(self, "Guardar modelo", ruta or self.doc.nombre + ".json", "Modelo (*.json)")
            if not ruta:
                return False
        try:
            self.doc.guardar(ruta)
        except OSError as e:
            QMessageBox.critical(self, "Guardar", "No se pudo guardar:\n%s" % e)
            return False
        self.ruta = ruta
        self.historial.marcar_guardado()
        self.titulo_cambiado.emit()
        self.aviso.emit("Guardado en " + ruta)
        return True

    def _listo(self):
        self.regenerar()
        if self.resultado.codigo:
            return True
        QMessageBox.warning(self, "Código", "Primero hay que corregir los errores que se ven abajo.")
        return False

    def escribir_codigo(self, carpeta):
        rutas = []
        for ext, t in ((".f90", self.resultado.codigo), (".dyr", self.resultado.dyr)):
            rutas.append(os.path.join(carpeta, self.doc.nombre + ext))
            with open(rutas[-1], "w", encoding="ascii", newline="\r\n") as f:
                f.write(t)
        return rutas

    def exportar(self):
        if not self._listo():
            return
        c = QFileDialog.getExistingDirectory(self, "Carpeta para el .f90 y el .dyr", os.path.dirname(self.ruta or ""))
        if not c:
            return
        hay = [e for e in (".f90", ".dyr") if os.path.exists(os.path.join(c, self.doc.nombre + e))]
        if hay and QMessageBox.question(self, "Exportar", "Ya existe %s en esa carpeta. ¿Reemplazar?" % " y ".join(
                self.doc.nombre + e for e in hay)) != QMessageBox.Yes:
            return
        try:
            self.aviso.emit("Exportado: " + ", ".join(self.escribir_codigo(c)))
        except OSError as e:
            QMessageBox.critical(self, "Exportar", str(e))

    def compilar(self, dll=None):
        if self.proceso or not self._listo():
            return
        if Pruebas.compilando:
            QMessageBox.information(self, "Compilar", "Hay otra compilación en curso; esperar a que termine.")
            return
        v = self.doc.psse
        if not dll:
            dll, _ = QFileDialog.getSaveFileName(self, "DLL para PSSE %d" % v, "%s_%d.dll" % (self.doc.nombre.lower(), v), "DLL (*.dll)")
            if not dll:
                return
        carpeta = os.path.dirname(os.path.abspath(dll))
        try:
            f90 = os.path.splitext(os.path.abspath(dll))[0] + ".f90"
            with open(f90, "w", encoding="ascii") as f:
                f.write(self.resultado.codigo)
        except OSError as e:
            QMessageBox.critical(self, "Compilar", str(e))
            return
        Pruebas.compilando = True
        self.boton_dll.setEnabled(False)
        self.boton_dll.setText("Compilando…")
        self._salida = ""
        p = self.proceso = QProcess(self)
        p.setProcessChannelMode(QProcess.MergedChannels)
        p.setWorkingDirectory(carpeta)
        p.finished.connect(lambda rc, _: self._compilado(rc, dll))
        p.errorOccurred.connect(lambda e: self._compilado(-1, dll) if e == QProcess.FailedToStart else None)
        p.start(sys.executable, [os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fortran", "compilar.py"),
                                 str(v), os.path.abspath(dll), f90])

    def _compilado(self, rc, dll):
        self._salida = bytes(self.proceso.readAll()).decode("utf-8", "replace")
        self.proceso = None
        Pruebas.compilando = False
        self.boton_dll.setEnabled(True)
        self.boton_dll.setText("Compilar DLL…")
        if rc == 0:
            self.aviso.emit("DLL lista: " + dll)
            it = QListWidgetItem("DLL para PSSE %d lista: %s" % (self.doc.psse, dll))
        else:
            err = [x.strip() for x in self._salida.splitlines() if "error" in x.lower()] or self._salida.splitlines()[-3:]
            it = QListWidgetItem("Error al compilar: " + (" | ".join(err[:4]) or "no arrancó el compilador"))
            it.setForeground(Qt.darkRed)
        self.mensajes.insertItem(0, it)
        self.mensajes.scrollToTop()


class PaginaBloque(QWidget):
    """Interior de un bloque del usuario. No se guarda por separado: cada cambio va al modelo que lo contiene."""
    titulo_cambiado = pyqtSignal()
    aviso = pyqtSignal(str)
    abrir_bloque = pyqtSignal(str)
    cerrar = pyqtSignal()

    def __init__(self, duena, nombre):
        super().__init__()
        self.duena, self.nombre = duena, nombre
        self.doc = self._leer()
        self.historial = Historial(self.doc)
        self.lienzo = Lienzo(self.doc)
        self.con, self.icon = Planilla("CON", lambda: self.doc), Planilla("ICON", lambda: self.doc)
        for w, t in ((self.con, "Parámetros"), (self.icon, "Parámetros ICON (entero o texto)")):
            w.rotular(t)
        datos = QSplitter()
        datos.addWidget(self.con)
        datos.addWidget(self.icon)
        datos.setSizes([640, 400])
        self.encabezado = QLabel()
        arriba = QWidget()
        arriba.setObjectName("encabezado")
        h = QHBoxLayout(arriba)
        h.setContentsMargins(10, 4, 8, 4)
        h.addWidget(self.encabezado)
        h.addStretch()
        for t, f in (("Nombre y descripción…", self.renombrar), ("Guardar en Master", lambda: self.lienzo.guardar_en_master(self.nombre)),
                     ("Ir al modelo", lambda: self.abrir_bloque.emit(""))):
            b = QPushButton(t)
            b.clicked.connect(lambda _, g=f: g())
            h.addWidget(b)
        self.sub = QTabWidget()
        self.sub.setTabPosition(QTabWidget.South)
        self.sub.setDocumentMode(True)
        self.sub.addTab(self.lienzo, "Diagrama")
        self.sub.addTab(datos, "Parámetros")
        self.mensajes = QListWidget()
        self.mensajes.itemClicked.connect(lambda it: it.data(Qt.UserRole) and self.ir_a(it.data(Qt.UserRole)))
        div = QSplitter(Qt.Vertical)
        div.addWidget(self.sub)
        div.addWidget(self.mensajes)
        div.setStretchFactor(0, 1)
        div.setSizes([700, 90])
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.addWidget(arriba)
        v.addWidget(div)
        self.lienzo.editado.connect(self.cambio)
        self.lienzo.abrir_propiedades.connect(self.propiedades)
        self.lienzo.aviso.connect(self.aviso)
        self.lienzo.abrir_bloque.connect(self.abrir_bloque)
        for w in (self.con, self.icon):
            w.editado.connect(self.cambio)
            w.problema.connect(lambda t: QMessageBox.warning(self, "Parámetros", t))
        duena.recargado.connect(self.refrescar)
        self._mostrar()

    def _leer(self):
        d = Documento.de_dict(self.duena.doc.bloques[self.nombre])
        d.compartir(self.duena.doc.bloques)
        return d

    def refrescar(self):
        """El modelo cambió por otro lado: deshacer, otra pestaña..."""
        bs = self.duena.doc.bloques
        if self.nombre not in bs:
            self.cerrar.emit()
            return
        if bs[self.nombre] != self.doc.a_dict():
            self.doc = self._leer()
            self.historial.registrar(self.doc)
        elif self.doc.bloques is not bs:
            self.doc.compartir(bs)
        self._mostrar()

    def cambio(self):
        self.historial.registrar(self.doc)
        self.duena.doc.poner_bloque(self.nombre, self.doc.a_dict())
        self.duena.cambio()                # avisa a todas las pestañas, también a ésta

    def mover_historial(self, paso):
        if self.historial.puede_deshacer if paso < 0 else self.historial.puede_rehacer:
            self.doc = self.historial.mover(paso)
            self.doc.compartir(self.duena.doc.bloques)
            self.duena.doc.poner_bloque(self.nombre, self.doc.a_dict())
            self.duena.cambio()

    def _mostrar(self):
        self.lienzo.poner(self.doc)
        self.con.cargar()
        self.icon.cargar()
        usos = sum(c.tipo == "#" + self.nombre for d in [self.duena.doc] + [
            self.duena.doc.bloques.interior(n) for n in self.duena.doc.bloques] for c in d.componentes.values())
        self.encabezado.setText("<b>%s</b> &nbsp; %s &nbsp; <span style='color:#5d6b7e'>bloque de %s, usado %d %s</span>" % (
            self.nombre, self.doc.descripcion, self.duena.doc.nombre, usos, "vez" if usos == 1 else "veces"))
        ms = self.lienzo.redes.mensajes()
        hay = {f.nombre for f in self.doc.con + self.doc.icon}
        for c in self.doc.componentes.values():
            for p in c.bloque.parametros:
                if p.clase in ("expresion", "puntos", "icon") and not (p.nombre in ("VMAX", "VMIN") and c.bloque.limitable and not c.limitado):
                    for n in sorted(nombres_param(p, c.params[p.nombre]) - hay):
                        ms.append(Mensaje("error", "%s: «%s» no está en los parámetros del bloque" % (c.id, n), c.id))
        self.lienzo.con_error = {m.id for m in ms if m.nivel == "error"}
        self.mensajes.clear()
        for m in sorted(ms, key=lambda m: m.nivel != "error"):
            it = QListWidgetItem(("Error: " if m.nivel == "error" else "Aviso: ") + m.texto)
            it.setForeground(Qt.darkRed if m.nivel == "error" else Qt.darkYellow)
            it.setData(Qt.UserRole, m.id)
            self.mensajes.addItem(it)
        if not ms:
            self.mensajes.addItem("Sin errores en este bloque")
        self.titulo_cambiado.emit()

    def regenerar(self):
        self._mostrar()
        self.duena.regenerar()

    def ir_a(self, id):
        self.sub.setCurrentWidget(self.lienzo)
        self.lienzo.mostrar(id)

    def propiedades(self, id):
        d = Propiedades(self.doc, id, self)
        if d.exec_():
            self.lienzo.elegidos = {d.c.id}
            self.cambio()
            if d.abrir:
                self.abrir_bloque.emit(d.c.tipo[1:])

    def renombrar(self):
        n, ok = QInputDialog.getText(self, "Bloque", "Nombre:", text=self.nombre)
        if not ok:
            return
        t, ok = QInputDialog.getText(self, "Bloque", "Descripción:", text=self.doc.descripcion)
        if not ok:
            return
        self.poner_nombre(n, t)

    def poner_nombre(self, nombre, descripcion):
        try:
            nuevo = self.duena.doc.renombrar_bloque(self.nombre, nombre)
        except ValueError as e:
            QMessageBox.warning(self, "Bloque", str(e))
            return
        self.nombre = self.doc.nombre = nuevo
        self.doc.descripcion = descripcion.strip()
        self.cambio()

    @property
    def titulo(self):
        return "%s › %s" % (self.duena.doc.nombre, self.nombre)

    # lo que se pide desde los menús y es del modelo entero
    def guardar(self, como=False):
        return self.duena.guardar(como)

    def exportar(self):
        self.duena.exportar()

    def compilar(self):
        self.duena.compilar()
