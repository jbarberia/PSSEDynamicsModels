"""Pruebas que usan PSSE de verdad (necesitan la licencia). Se saltean si no está instalado:  pytest -m "not psse"  las excluye."""
import os

import modelos
import pytest
from PyQt5.QtCore import QEventLoop, QTimer
from PyQt5.QtWidgets import QApplication

from app.ensayo import medidas
from app.interfaz.ventana import Ventana

app = QApplication.instance() or QApplication([])
def psse(f):
    return pytest.mark.psse(pytest.mark.skipif(not os.path.isdir(r"C:\Program Files\PTI\PSSE36\36.6"), reason="sin PSSE 36")(f))


def corre(p, segundos=110):
    b, r = QEventLoop(), []
    p.pruebas.terminado.connect(lambda ok: (r.append(ok), b.quit()))
    QTimer.singleShot(0, p.pruebas.correr)
    QTimer.singleShot(segundos * 1000, b.quit)
    b.exec_()
    return bool(r and r[0])


def test_medidas():
    t = [i * 0.01 for i in range(1001)]
    y = [1.0 if x < 1 else 1.0 + 0.5 * (1 - 2.718281828 ** (-(x - 1) / 0.2)) for x in t]
    m = medidas(t, y, 1.0)
    assert abs(m["final"] - 1.5) < 1e-6 and m["sobrepico"] < 0.01
    assert abs(m["subida"] - 0.2 * 2.197) < 0.02 and abs(m["establecimiento"] - 0.6) < 0.02
    assert medidas(t, [1.0] * 1001, 1.0)["sobrepico"] is None


@psse
def test_escalon_contra_el_estandar_en_las_dos_versiones():
    v = Ventana()
    d = modelos.sexs()
    d.lugar["BARRA"] = "4021"                       # la prueba usa siempre su propio caso, no la barra del .dyr
    p = v.agregar(d)
    q = p.pruebas
    q.ensayo.setCurrentIndex(q.ensayo.findData("vref"))
    q.otra.setChecked(True)
    q.estandar.setPlainText("1 'SEXS' 1 0.1 10.0 100.0 0.05 0.0 5.0 /")
    assert corre(p), q.estado.text()
    assert [c[0] for c in q.corridas] == ["MISEXS, PSSE 36", "MISEXS, PSSE 34", "Comparación, PSSE 36"]
    a, b, c = (x[1] for x in q.corridas)
    assert max(abs(x - y) for x, y in zip(a["ETRM"], b["ETRM"])) < 1e-5
    assert max(abs(x - y) for x, y in zip(a["ETRM"], c["ETRM"])) < 1e-5
    assert "sobrepico" in q.estado.text() and len(q.graficos) == 2
    dlls = dict(q.dlls)
    q.ensayo.setCurrentIndex(q.ensayo.findData("vacio"))
    q.otra.setChecked(False)
    q.estandar.clear()
    q.superponer.setChecked(True)
    assert corre(p) and q.dlls == dlls     # no se recompila si el código es el mismo
    carpeta = q.dir
    p.historial.marcar_guardado()
    v.close()
    assert not os.path.exists(carpeta)


@psse
def test_errores_de_la_prueba():
    v = Ventana()
    p = v.agregar(modelos.tgov1())
    q = p.pruebas
    assert [q.ensayo.itemData(i) for i in range(q.ensayo.count())] == ["senal", "gref", "aislado", "falla", "flat"]
    q.ensayo.setCurrentIndex(1)
    q.t.setText("diez")
    assert not corre(p) and "duración" in q.estado.text()
    q.t.setText("5")
    p.doc.con[2].valor = "0.3"             # VMAX por debajo de la potencia inicial
    assert corre(p)
    assert q.corridas[0][3] and "VALVULA" in q.estado.text(), q.estado.text()
    p.historial.marcar_guardado()
    v.close()


@psse
def test_perturbar_el_modelo_solo():
    v = Ventana()
    p = v.agregar(modelos.en_bloque())
    q = p.pruebas
    assert q.ensayo.currentData() == "senal" and q.solo.isChecked()
    q.t.setText("5")
    assert corre(p), q.estado.text()
    d = q.corridas[0][1]
    assert max(d["ETRM"]) - min(d["ETRM"]) < 1e-4                    # la máquina no se entera
    vistas = [q.senales.item(i).text() for i in range(q.senales.count()) if q.senales.item(i).checkState()]
    assert len(vistas) == 2 and all("(señal)" in x for x in vistas) and "sobrepico" in q.estado.text()
    dlls = dict(q.dlls)
    q.que.setCurrentIndex(q.que.findText("CON KA"))
    q.amp.setText("5")
    assert corre(p) and q.dlls == dlls, q.estado.text()              # cambiar qué se perturba no recompila
    p.historial.marcar_guardado()
    v.close()


@psse
def test_rele_avisa_y_no_maniobra_si_esta_solo():
    v = Ventana()
    p = v.agregar(modelos.rele(accion="BAT_DIST_MACHINE_TRIP,1,'1'"))
    q = p.pruebas
    q.amp.setText("0.3")
    q.t.setText("3")
    assert corre(p), q.estado.text()
    assert "actua por sobretension" in q.estado.text() and "en la red haria: disparo de maquina" in q.estado.text()
    d = q.corridas[0][1]
    assert max(d["POWR"]) - min(d["POWR"]) < 1e-3
    q.solo.setChecked(False)
    assert corre(p), q.estado.text()
    assert abs(q.corridas[0][1]["POWR"][-1]) < 1e-3 and "haria" not in q.estado.text()
    p.historial.marcar_guardado()
    v.close()


@psse
def test_clase_con_equipo_y_acompanante():
    """Una protección de una línea de cc: la red lleva la línea y el panel compila también un modelo para ella."""
    v = Ventana()
    p = v.muestra("PDC2")
    p.doc.con[0].valor = "0.9"
    p.regenerar()
    q = p.pruebas
    q.ensayo.setCurrentIndex(q.ensayo.findData("falla"))
    assert corre(p), q.estado.text()
    d = q.corridas[0][1]
    assert not q.corridas[0][2] and "actua por subtension" in q.estado.text()
    assert min(d["V_BARRA3"]) < 0.8 < d["V_BARRA3"][0] and any(k.startswith("MOD_VAR") for k in d)
    assert [g for g in q.graficos] and "RELE" in " ".join(q.senales.item(i).text() for i in range(q.senales.count()))
    p.historial.marcar_guardado()
    v.close()
