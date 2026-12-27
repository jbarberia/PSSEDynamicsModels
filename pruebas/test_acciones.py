"""Menús, diálogos, atajos, arrastre y planilla."""
import json
import os

import modelos
import pytest
from PyQt5.QtCore import QEvent, QMimeData, QPoint, QPointF, Qt
from PyQt5.QtGui import QContextMenuEvent, QDropEvent, QMouseEvent, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMenu, QMessageBox
from test_interfaz import app, arrastra, clic, pos, tecla, v  # noqa: F401

from app.fortran import generar
from app.interfaz.propiedades import DatosModelo, Propiedades
from app.nucleo import Documento, FilaCon, Historial, Redes
from app.nucleo.convertir import convertir


@pytest.fixture
def menu(monkeypatch):
    """Abre el menú contextual en un punto y elige una opción por su texto."""
    pedido = {}

    def exec_(m, *a):
        def todas(x):
            for ac in x.actions():
                if ac.menu():
                    yield from todas(ac.menu())
                elif not ac.isSeparator():
                    yield ac
        pedido["hay"] = {ac.text(): ac.isEnabled() for ac in todas(m)}
        for ac in todas(m):
            if ac.text() == pedido.get("elige"):
                ac.trigger()
                return
        assert not pedido.get("elige"), "%s no está en %s" % (pedido["elige"], list(pedido["hay"]))
    monkeypatch.setattr(QMenu, "exec_", exec_)

    def abrir(l, x, y, elige=None):
        pedido.update(elige=elige, hay={})
        l.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Mouse, pos(l, x, y), QPoint(0, 0)))
        return pedido["hay"]
    return abrir


@pytest.fixture
def texto(monkeypatch):
    """Lo que se escribe en los diálogos de una línea, en orden."""
    cola = []
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: cola.pop(0))
    return cola


def test_menu_de_un_componente(v, menu, texto):
    p = v.agregar(modelos.sexs())
    l = p.lienzo
    app.processEvents()
    hay = menu(l, 40, 0)
    assert {"Propiedades…", "Copiar", "Cortar", "Girar", "Espejar", "Borrar", "Convertir en bloque…", "Agrupar"} <= set(hay)
    assert not hay["Agrupar"] and "Abrir el bloque" not in hay and l.elegidos == {"LAG1"}
    menu(l, 40, 0, "Girar")
    assert p.doc.componentes["LAG1"].rot == 1
    tecla(l, Qt.Key_Z)
    texto.append(("avr", True))
    menu(l, 40, 0, "Convertir en bloque…")
    c = p.doc.componentes["AVR1"]
    abiertos = []
    p.abrir_bloque.connect(abiertos.append)
    assert "Guardar en Master" in menu(l, c.x, c.y)
    menu(l, c.x, c.y, "Abrir el bloque")
    assert abiertos == ["AVR"] and v.pagina.titulo == "MISEXS › AVR"
    menu(l, c.x, c.y, "Cortar")
    assert "AVR1" not in p.doc.componentes
    assert menu(l, 60, 25)["Pegar"]
    menu(l, 60, 25, "Pegar")
    assert (p.doc.componentes["AVR1"].x, p.doc.componentes["AVR1"].y) == (60, 25)


def test_menu_del_fondo(v, menu):
    l = v.pagina.lienzo
    l.ver_todo()
    app.processEvents()
    n = len(l.doc.componentes)
    menu(l, 10, 5, "Ganancia")
    assert len(l.doc.componentes) == n + 1
    menu(l, 25, 5, "Cable (Ctrl+W)")
    assert l.modo_cable


def test_insertar_un_bloque_del_modelo_enlaza_sus_datos(v, menu):
    p = v.agregar(modelos.en_bloque())
    app.processEvents()
    l = p.lienzo
    q = l.mapToScene(l.viewport().rect().bottomLeft())
    menu(l, q.x() / 10 + 12, q.y() / 10 - 5, "EXCITATRIZ")
    c = next(c for c in p.doc.componentes.values() if c.tipo == "#EXCITATRIZ")
    assert c.params and all(k == x for k, x in c.params.items())


def test_convertir_sin_nada_o_mal(v, texto, monkeypatch):
    p = v.agregar(modelos.sexs())
    avisos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: avisos.append(a[-1]))
    antes = p.doc.a_dict()
    p.lienzo.elegidos = set()
    p.lienzo.convertir()
    p.lienzo.elegidos = {"LAG1"}
    texto += [("2mal", True), ("bien", False)]
    p.lienzo.convertir()
    p.lienzo.convertir()
    assert len(avisos) == 1 and p.doc.a_dict() == antes and not texto


def test_reemplazar_y_quitar_de_master(v, menu, monkeypatch, tmp_path):
    monkeypatch.setenv("EDITOR_BIBLIOTECA", str(tmp_path / "b"))
    p = v.agregar(modelos.en_bloque())
    p.lienzo.guardar_en_master("LAZO")
    f = tmp_path / "b" / "LAZO.json"
    f.write_text("viejo")
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
    p.lienzo.guardar_en_master("LAZO")
    assert f.read_text() == "viejo"                             # sin el sí no se pisa
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    p.lienzo.guardar_en_master("LAZO")
    assert json.loads(f.read_text(encoding="utf-8"))["nombre"] == "LAZO"
    m = v.master
    c, = [c for c in m.doc.componentes.values() if c.definido]
    v.pestanas.setCurrentIndex(0)
    m.centerOn(c.x * 10, c.y * 10)
    app.processEvents()
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
    menu(m, c.x, c.y, "Quitar de Master…")
    assert f.exists()
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    menu(m, c.x, c.y, "Quitar de Master…")
    assert not f.exists() and not [c for c in m.doc.componentes.values() if c.definido]


def test_master_no_se_modifica(v):
    antes = v.master.doc.a_dict()
    v.pestanas.setCurrentIndex(0)
    c = next(c for c in v.master.doc.componentes.values() if c.tipo == "GANANCIA")
    v.master.centerOn(c.x * 10, c.y * 10)
    app.processEvents()
    clic(v.master, c.x, c.y)
    for k in (Qt.Key_X, Qt.Key_V, Qt.Key_R, Qt.Key_B):
        tecla(v.master, k)
    tecla(v.master, Qt.Key_Delete, Qt.NoModifier)
    assert v.master.doc.a_dict() == antes


def test_arrastrar_desde_master(v):
    c = next(c for c in v.master.doc.componentes.values() if c.tipo == "GANANCIA")
    v.master.elegidos = {c.id}
    datos = v.master._mime()
    assert isinstance(datos, QMimeData) and not v.master._miniatura().isNull()
    l = v.pagina.lienzo
    l.ver_todo()
    app.processEvents()
    e = QDropEvent(QPointF(pos(l, 10, 10)), Qt.CopyAction, datos, Qt.LeftButton, Qt.NoModifier)
    l.dropEvent(e)
    n, = l.doc.componentes.values()
    assert e.isAccepted() and n.tipo == "GANANCIA" and (n.x, n.y) == (10, 10)


def test_zoom_y_desplazamiento(v):
    l = v.agregar(modelos.sexs()).lienzo
    app.processEvents()
    a = l.transform().m11()

    def rueda(d, mod):
        q = QPointF(200, 200)
        l.wheelEvent(QWheelEvent(q, q, QPoint(), QPoint(0, d), Qt.NoButton, mod, Qt.NoScrollPhase, False))
    rueda(120, Qt.ControlModifier)
    assert l.transform().m11() > a
    for _ in range(60):
        rueda(120, Qt.ControlModifier)
    assert l.transform().m11() < 5
    for _ in range(80):
        rueda(-120, Qt.ControlModifier)
    assert l.transform().m11() > 0.19
    tecla(l, Qt.Key_0)
    antes = l.transform().m11()
    rueda(120, Qt.NoModifier)
    assert l.transform().m11() == antes
    doc = l.doc.a_dict()
    q = QPoint(300, 200)
    QTest.mousePress(l.viewport(), Qt.MiddleButton, Qt.NoModifier, q)
    h = l.horizontalScrollBar().value()
    QApplication.sendEvent(l.viewport(), QMouseEvent(QEvent.MouseMove, QPointF(260, 180), Qt.NoButton, Qt.MiddleButton, Qt.NoModifier))
    QTest.mouseRelease(l.viewport(), Qt.MiddleButton, Qt.NoModifier, q)
    assert l.horizontalScrollBar().value() == h + 40 and l.doc.a_dict() == doc


def test_doble_clic_abre_propiedades_o_termina_el_cable(v, monkeypatch):
    p = v.agregar(modelos.sexs())
    app.processEvents()
    vistos = []
    monkeypatch.setattr(Propiedades, "exec_", lambda d: vistos.append(d.c.id) or 0)
    antes = p.doc.a_dict()
    QTest.mouseDClick(p.lienzo.viewport(), Qt.LeftButton, Qt.NoModifier, pos(p.lienzo, 40, 0))
    assert vistos == ["LAG1"] and p.doc.a_dict() == antes
    l = p.lienzo
    l.poner_modo_cable(True)
    clic(l, 20, 12)
    clic(l, 30, 12)
    QTest.mouseDClick(l.viewport(), Qt.LeftButton, Qt.NoModifier, pos(l, 30, 14))
    assert not l.trazo and any(c.puntos[0] == (20, 12) for c in p.doc.cables.values())


def test_seleccion(v):
    l = v.agregar(modelos.sexs()).lienzo
    app.processEvents()
    clic(l, 40, 0)
    clic(l, 26, 0, mod=Qt.ControlModifier)
    assert l.elegidos == {"LAG1", "LDLG1"}
    clic(l, 40, 0, mod=Qt.ControlModifier)
    assert l.elegidos == {"LDLG1"}
    tecla(l, Qt.Key_A)
    assert l.elegidos == set(l.doc.componentes) | set(l.doc.cables)
    tecla(l, Qt.Key_Escape, Qt.NoModifier)
    assert not l.elegidos
    i = next(iter(l.doc.cables))
    l.mostrar(i)
    assert l.elegidos == {i}


def test_propiedades_y_datos_desde_la_pagina(v, monkeypatch):
    p = v.agregar(modelos.en_bloque())
    b = next(c.id for c in p.doc.componentes.values() if c.definido)

    def exec_(d):
        d._abrir()
        return d.result()
    monkeypatch.setattr(Propiedades, "exec_", exec_)
    p.propiedades(b)
    q = v.pagina
    assert q.titulo.endswith("LAZO")
    q.propiedades("EXCITATRIZ1")                                # el de adentro del otro
    assert v.pagina.titulo.endswith("EXCITATRIZ")
    v.pagina.abrir_bloque.emit("")
    assert v.pagina is p
    monkeypatch.setattr(DatosModelo, "exec_", lambda d: (d.nombre.setText("otro"), d.accept(), d.result())[-1])
    p.editar_datos()
    assert p.doc.nombre == "OTRO" and "SUBROUTINE OTRO" in p.resultado.codigo


@pytest.mark.parametrize("campo,valor,dice", [("nombre", "2x", "empieza con letra"), ("BARRA", "abc", "número"), ("ID", "123", "dos caracteres")])
def test_datos_del_modelo_malos(v, campo, valor, dice):
    d = DatosModelo(v.pagina.doc, v.pagina)
    d.campos.get(campo, d.nombre).setText(valor)
    d.accept()
    assert d.result() != QDialog.Accepted and dice in d.nota.text()


def test_nombre_repetido_en_propiedades(v):
    p = v.agregar(modelos.sexs())
    d = Propiedades(p.doc, "LAG1", p)
    d.nombre.setText("LDLG1")
    d.accept()
    assert d.result() != QDialog.Accepted and "Ya existe" in d.nota.text() and "LAG1" in p.doc.componentes


def test_tabulador_en_el_codigo(v):
    p = v.agregar(modelos.rele())
    d = Propiedades(p.doc, "LOGICA", p)
    w = d.campos["CALCULO"]
    QTest.keyClick(w, Qt.Key_Tab)
    QTest.keyClicks(w, "x = 1")
    assert w.text() == "   x = 1"


def test_renombrar_un_bloque(v, texto, monkeypatch):
    p = v.agregar(modelos.en_bloque())
    q = v.abrir_bloque(p, "LAZO")
    texto += [("nada", False), ("lazo2", True), ("d", False), ("lazo2", True), ("Lazo de tensión", True)]
    q.renombrar()
    q.renombrar()
    assert q.nombre == "LAZO"
    q.renombrar()
    p.regenerar()
    assert q.nombre == "LAZO2" and p.doc.bloques["LAZO2"]["descripcion"] == "Lazo de tensión" and p.resultado.codigo and not texto
    malos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: malos.append(a[-1]))
    q.poner_nombre("EXCITATRIZ", "")
    assert malos and q.nombre == "LAZO2"


def test_error_adentro_de_un_bloque(v):
    p = v.agregar(modelos.en_bloque())
    q = v.abrir_bloque(p, "EXCITATRIZ")
    q.doc.componentes["EXCIT"].params["T"] = "NOESTA"
    q.cambio()
    p.regenerar()
    assert "NOESTA" in q.mensajes.item(0).text() and q.lienzo.con_error == {"EXCIT"} and not p.resultado.codigo
    assert next(iter(p.lienzo.con_error)) in p.doc.componentes      # en el modelo se marca el bloque que se ve
    q.mensajes.itemClicked.emit(q.mensajes.item(0))
    assert q.lienzo.elegidos == {"EXCIT"}
    p.mover_historial(-1)                                          # deshacer en el modelo llega a la pestaña del bloque
    assert q.doc.componentes["EXCIT"].params["T"] != "NOESTA" and "Sin errores" in q.mensajes.item(0).text()


def test_guardar_y_exportar_con_dialogos(v, tmp_path, monkeypatch):
    p = v.agregar(modelos.sexs())
    p.cambio()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: ("", ""))
    assert not p.guardar(True) and p.ruta is None
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / "x.json"), ""))
    q = v.abrir_bloque(p, next(iter(p.doc.bloques))) if p.doc.bloques else p
    assert q.guardar() and Documento.abrir(str(tmp_path / "x.json")).a_dict() == p.doc.a_dict()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a, **k: str(tmp_path))
    p.exportar()
    f = tmp_path / "MISEXS.f90"
    assert f.read_text() == p.resultado.codigo
    f.write_text("mío")
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.No)
    p.exportar()
    assert f.read_text() == "mío"
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    p.exportar()
    assert f.read_text() == p.resultado.codigo
    malos = []
    for n in ("critical", "warning"):
        monkeypatch.setattr(QMessageBox, n, lambda *a: malos.append(a[-1]))
    p.ruta = str(tmp_path / "no" / "existe" / "x.json")
    assert not p.guardar()
    p.doc.borrar(["LAG1"])
    p.exportar()
    assert len(malos) == 2 and f.exists()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(tmp_path / "d.png"), ""))
    v.imagen()
    assert (tmp_path / "d.png").stat().st_size > 1000


def test_guardar_desde_un_bloque_guarda_el_modelo(v, tmp_path):
    p = v.agregar(modelos.en_bloque())
    p.ruta = str(tmp_path / "m.json")
    q = v.abrir_bloque(p, "LAZO")
    q.doc.descripcion = "nueva"
    q.cambio()
    assert q.guardar() and Documento.abrir(p.ruta).bloques["LAZO"]["descripcion"] == "nueva" and not p.historial.modificado


def test_cerrar_la_ventana_con_cambios(v, monkeypatch):
    p = v.agregar(modelos.sexs())
    p.doc.descripcion = "x"
    p.cambio()
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Cancel)
    assert not v.close() and v.isVisible()


def test_abrir_reemplaza_el_modelo_vacio(v, tmp_path, monkeypatch):
    modelos.sexs().guardar(str(tmp_path / "s.json"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: ("", ""))
    assert v.abrir() is None and len(v.paginas) == 1
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a, **k: (str(tmp_path / "s.json"), ""))
    p = v.abrir()
    assert v.paginas == [p] and v.nuevo().doc.nombre == "MODELO1" and v.nuevo().doc.nombre == "MODELO2"


# ---- planilla --------------------------------------------------------------------------------------------------------
def test_filas_de_la_planilla(v):
    p = v.agregar(modelos.sexs())
    t, n = p.con.tabla, len(p.doc.con)
    t.setCurrentCell(0, 1)
    p.con.agregar()
    assert [f.nombre for f in p.doc.con][:2] == ["TA_TB", "P1"] and t.currentRow() == 1
    p.con.agregar()
    assert p.doc.con[2].nombre == "P2"
    t.setCurrentCell(1, 1)
    p.con.quitar()
    assert len(p.doc.con) == n + 1 and "P1" not in [f.nombre for f in p.doc.con]
    p.con.correr(-1)
    p.con.correr(-1)                                               # en el tope no pasa nada
    p.icon.agregar()
    assert p.doc.icon[0].nombre == "N1"
    t.setRangeSelected(__import__("PyQt5.QtWidgets", fromlist=["x"]).QTableWidgetSelectionRange(0, 1, 1, 2), True)
    t.setFocus()
    tecla(t, Qt.Key_C)
    assert QApplication.clipboard().text().count("\t") == 2


def test_pegar_celdas(v, monkeypatch):
    p = v.agregar(modelos.sexs())
    malos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: malos.append(a[-1]))
    n = len(p.doc.con)
    p.con.pegar(n - 1, 2, [["7,5"], ["abc"], ["3"]])               # pasa del final: agrega filas
    assert [f.valor for f in p.doc.con][n - 1:] == ["7.5", "0.0", "3"] and "abc" in malos[0]
    p.con.pegar(0, 1, [["2mal"]])
    assert "2mal" in malos[1] and p.doc.con[0].nombre == "TA_TB"
    p.con.pegar(0, 1, [["EMAX", "x"], ["1x", "2"]])
    assert len(malos) == 3


# ---- núcleo: lo que tiene que rechazar -------------------------------------------------------------------------------
def test_documento_rechaza():
    d = modelos.en_bloque()
    for f in (lambda: d.agregar("GANANCIA", 0, 0, "SUM1"), lambda: d.agregar("#NOHAY", 0, 0), lambda: d.agregar("GANANCIA", 0, 0, NOES="1"),
              lambda: d.renombrar_componente("SUM1", "2x"), lambda: d.renombrar_componente("SUM1", "VREF"), lambda: d.renombrar_fila(d.con[0], "1x"),
              lambda: d.renombrar_bloque("LAZO", "2x"), lambda: d.renombrar_bloque("LAZO", "EXCITATRIZ")):
        antes = d.a_dict()
        with pytest.raises(ValueError):
            f()
        assert d.a_dict() == antes
    assert d.renombrar_bloque("LAZO", "lazo") == "LAZO"


def test_renombrar_el_bloque_de_adentro():
    d = modelos.en_bloque()
    antes = generar(d, 36)
    d.renombrar_bloque("EXCITATRIZ", "EXC2")
    assert "#EXC2" in json.dumps(d.bloques["LAZO"]) and "EXCITATRIZ" not in d.bloques and generar(d, 36).codigo and antes.codigo
    d.renombrar_componente("SUM1", "SUMA")
    assert generar(d, 36).codigo


def test_grupos_siguen_a_los_componentes():
    d = modelos.sexs()
    d.grupos["G"] = ["LAG1", "LDLG1"]
    d.renombrar_componente("LAG1", "REG")
    assert d.grupos["G"] == ["REG", "LDLG1"]
    b = convertir(d, {"REG"}, "R")
    assert set(d.grupos["G"]) == {"LDLG1", b.id}
    d.borrar(["LDLG1", b.id])
    assert not d.grupos


def test_convertir_rechaza_puertos_y_repetidos():
    d = modelos.en_bloque()
    x = Documento.de_dict(d.bloques["LAZO"])
    x.compartir(d.bloques)
    puerto = next(c.id for c in x.componentes.values() if c.tipo == "PUERTO_E")
    for doc, ids, n in ((x, {puerto}, "N"), (d, {"SUM1"}, "LAZO")):
        with pytest.raises(ValueError):
            convertir(doc, ids, n)


def test_salidas_unidas():
    d = Documento("X")
    for i, y in (("K1", 0), ("K2", 10)):
        d.agregar("CONSTANTE", 0, y, i)
    a, b = [(p.x, p.y) for i in ("K1", "K2") for p in d.componentes[i].puertos()]
    d.conectar(a, b)
    assert any("Salidas unidas" in m.texto for m in Redes(d).mensajes())


def test_historial_largo():
    d = Documento("X")
    h = Historial(d)
    h.marcar_guardado()
    for n in range(400):
        d.descripcion = str(n)
        h.registrar(d)
    pasos = 0
    while h.puede_deshacer:
        d = h.mover(-1)
        pasos += 1
    assert 20 < pasos < 400 and h.modificado                      # lo guardado ya salió de la memoria
    d.descripcion = "otra rama"
    h.registrar(d)
    assert not h.puede_rehacer and h.puede_deshacer


def test_ejemplos_del_repo():
    c = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ejemplos")
    vistos = [f for f in os.listdir(c) if f.endswith(".json")]
    assert len(vistos) >= 6
    for f in vistos:
        for ver in (34, 36):
            r = generar(Documento.abrir(os.path.join(c, f)), ver)
            assert r.codigo and not r.mensajes, (f, r.mensajes)


def test_parametro_de_un_bloque_que_ya_no_existe():
    d = modelos.en_bloque()
    b = next(c for c in d.componentes.values() if c.definido)
    x = Documento.de_dict(d.bloques["LAZO"])
    x.compartir(d.bloques)
    x.con.append(FilaCon("NUEVO", "3.5"))
    d.poner_bloque("LAZO", x.a_dict())
    assert b.params["NUEVO"] == "3.5"                              # toma el valor por defecto
    x.con = [f for f in x.con if f.nombre != "NUEVO"]
    d.poner_bloque("LAZO", x.a_dict())
    assert "NUEVO" not in b.params and generar(d, 36).codigo
