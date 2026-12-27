"""ICON de texto: planilla, código, .dyr y llegada a los bloques de Fortran."""
import modelos
import os

import pytest
from PyQt5.QtWidgets import QApplication

from app.fortran import generar
from app.interfaz.planilla import Planilla
from app.nucleo import Documento, FilaCon, FilaIcon
from app.nucleo.convertir import convertir
from app.nucleo.expresiones import texto_de, valor_icon

app = QApplication.instance() or QApplication([])
V = pytest.mark.parametrize("version", (34, 36))


def errores(d, version=36):
    return " | ".join(m.texto for m in generar(d, version).mensajes if m.nivel == "error")


def trafo(ckt="'1'", mid="'2'"):
    """La corriente de un arrollamiento contra un umbral, y el disparo de una máquina: los datos llegan por cable."""
    d = Documento("XFMR", "OTR3")
    d.icon = [FilaIcon("IB", "3"), FilaIcon("JB", "4"), FilaIcon("KB", "2"), FilaIcon("CKT", ckt), FilaIcon("MBUS", "4021"), FilaIcon("MID", mid)]
    d.con = [FilaCon("IMAX", "720")]
    d.agregar("FORTRAN", 0, 0, "MIDE", ENTRADAS="A, B, C, CK", SALIDAS="AMPS", CALCULO='CALL WNDDAT(A, B, C, CK, "AMPS", AMPS, IERR)')
    d.agregar("FORTRAN", 40, 0, "ABRE", ENTRADAS="I, NB, ID", SALIDAS="", CALCULO="", PASO="IF (I > IMAX) CALL DIST_MACHINE_TRIPAPI(NB, ID, IERR)")
    for b, p, v in (("MIDE", "A", "IB"), ("MIDE", "B", "JB"), ("MIDE", "C", "KB"), ("MIDE", "CK", "CKT"), ("ABRE", "NB", "MBUS"), ("ABRE", "ID", "MID")):
        q = next(x for x in d.componentes[b].puertos() if x.nombre == p)
        d.agregar("CONSTANTE", q.x - 3, q.y, "K_" + v, VALOR=v)
    modelos.unir(d, "MIDE", "AMPS", "ABRE", "I", (20, 0), (20, -2))
    d.ordenar_var()
    return d


@pytest.mark.parametrize("v,sale", [("3", 3), (" -3 ", -3), ("'1'", "1"), ('"AB C"', "AB C"), ("'ABC-EFG 1JKL'", "ABC-EFG 1JKL")])
def test_valor(v, sale):
    assert valor_icon(v) == sale and type(valor_icon(v)) is type(sale)


@pytest.mark.parametrize("v", ["", "A", "1.5", "''", "'  '", "'ABCDEFGHIJKLM'", "'ñ'", "'a\"b'", "'a'b'"])
def test_valor_malo(v):
    with pytest.raises(ValueError):
        valor_icon(v)
    d = trafo()
    d.icon[0].valor = v
    assert "valor no válido" in errores(d)


@V
def test_llega_por_cable_con_su_tipo(version):
    r = generar(trafo(), version)
    assert not [m for m in r.mensajes], r.mensajes
    lee = "GET_%s(M%s)" if version == 36 else "%s(M%s)"
    assert "CALL BLQ_MIDE(2, %s, %s, %s, %s, V_MIDE__AMPS)" % tuple(lee % x for x in (("ICON", ""), ("ICON", "+1"), ("ICON", "+2"), ("CHRICN", "+3"))) in r.codigo
    assert "INTEGER, INTENT(IN) :: NB" in r.codigo and "CHARACTER(LEN=*), INTENT(IN) :: CK" in r.codigo
    assert "CALL DISPARA_MAQUINA(NB, ID, IERR)" in r.codigo and "TRIPAPI" not in r.codigo
    assert "V_K_" not in r.codigo                       # no pasan por una variable REAL
    assert r.dyr.split("0 1\n")[1].split()[:6] == ["3", "4", "2", "'1'", "4021", "'2'"]
    assert "A,1X" in r.codigo and "ADJUSTR(" in r.codigo


@V
def test_por_nombre_y_en_una_rama(version):
    d = modelos.rele(accion="CALL DISPARA_MAQUINA(NB, ID)")
    d.icon = [FilaIcon("NB", "1"), FilaIcon("ID", "'2'"), FilaIcon("CK", "'1'"), FilaIcon("NB2", "2")]
    d.agregar("RAMA", 0, 30, "FL", DESDE="NB", HASTA="NB2", CIRCUITO="CK")
    d.agregar("SCOPE", 4, 30, "P")
    d.ordenar_var()
    r = generar(d, version)
    assert not r.mensajes, r.mensajes
    assert "CHARACTER(LEN=12) :: ID" in r.codigo and "INTEGER :: NB" in r.codigo
    assert "CIRCUITO(" not in r.codigo and ("GET_CHRICN(M+2)" if version == 36 else "CHRICN(M+2)") in r.codigo


def test_un_texto_donde_va_un_numero():
    d = modelos.sexs()
    d.icon = [FilaIcon("T", "'AB'")]
    d.componentes["LAG1"].params["K"] = "KA*T"
    assert "«T» es un texto" in errores(d)
    d = modelos.avr_con_lazo()
    d.icon[0].valor = "'0'"
    assert "«USAR» es un texto" in errores(d)
    d = trafo()
    d.agregar("SCOPE", d.componentes["K_CKT"].x + 3, d.componentes["K_CKT"].y, "VE")
    d.ordenar_var()
    assert "sólo puede entrar a un bloque de Fortran" in errores(d)


def test_entero_donde_va_un_identificador():
    assert "CK es un identificador" in errores(trafo(ckt="1"))
    assert "ID es un identificador" in errores(trafo(mid="2"))
    d = trafo()
    d.componentes["K_IB"].params["VALOR"] = "3.0"
    assert "A es un número de barra" in errores(d)


def test_entero_que_va_a_los_dos_lados():
    d = trafo()
    d.agregar("SCOPE", d.componentes["K_IB"].x + 3, d.componentes["K_IB"].y, "VE")
    d.ordenar_var()
    r = generar(d, 36)
    assert not r.mensajes and "V_K_IB = GET_ICON(M)" in r.codigo and "SET_VAR(REAL(V_K_IB)" in r.codigo and "CALL BLQ_MIDE(2, GET_ICON(M)," in r.codigo


def test_texto_escrito_en_la_constante():
    d = trafo()
    d.componentes["K_CKT"].params["VALOR"] = "'B1'"
    assert "GET_ICON(M+2), 'B1'," in generar(d, 36).codigo
    d.componentes["K_CKT"].params["VALOR"] = "'DEMASIADO LARGO'"
    assert "de 1 a 12" in errores(d)


def test_adentro_de_un_bloque_y_guardado(tmp_path):
    d = trafo()
    convertir(d, ["ABRE", "K_MBUS", "K_MID"], "DISPARO")
    f = str(tmp_path / "x.json")
    d.guardar(f)
    r = generar(Documento.abrir(f), 36)
    assert not [m for m in r.mensajes if m.nivel == "error"], r.mensajes
    assert "CHARACTER(LEN=*), INTENT(IN) :: ID" in r.codigo and "'2'" in r.dyr


def test_ensayo_no_lista_los_textos():
    r = generar(trafo(), 36, dict(senal=1, solo=1, forma="escalon", amp=1.0))
    assert r.codigo and not [n for n, _ in r.senales if n.startswith("K_")]


@V
def test_un_numero_como_condicion(version):
    d = modelos.rele(accion="IF (HECHO) CALL AVISA('IF (V)') ! IF (V)\nIF (.NOT. HECHO) DESDE = 0.0\nIF (N) DESDE = 1.0")
    d.icon = [FilaIcon("N", "1")]
    c = generar(d, version).codigo
    assert "IF (HECHO /= 0.0) CALL AVISA('IF (V)')" in c and "IF (HECHO == 0.0) DESDE" in c and "IF (N /= 0) DESDE" in c


def test_nota_larga_al_final_de_una_linea():
    d = modelos.rele(accion="DESDE = 0.0   ! " + "nota larga " * 14)
    c = generar(d, 36).codigo
    assert all(len(x) <= 132 for x in c.splitlines())
    n = [x.strip() for x in c.splitlines()].index("DESDE = 0.0")
    assert c.splitlines()[n - 1].strip().startswith("! nota larga")


def test_dist_sin_equivalente_avisa_y_deja_generar():
    r = generar(modelos.rele(accion="CALL DIST_3WIND_TRIPAPI(1, 2, 3, '1', IERR)"), 36)
    assert r.codigo and any(m.nivel == "aviso" and "DIST_3WIND_TRIPAPI" in m.texto for m in r.mensajes)


def test_planilla():
    d = Documento("X", "EXC")
    d.icon = [FilaIcon("A"), FilaIcon("B")]
    p, malos = Planilla("ICON", lambda: d), []
    p.problema.connect(malos.append)
    for escribe, queda in (("5", "5"), ("ABC", "'ABC'"), ("'1'", "'1'"), ('"T,1"', "'T,1'"), ("7", "7")):
        p.escribir(0, 2, escribe)
        assert d.icon[0].valor == queda
    for malo in ("1.5", "", "UNO DEMASIADO LARGO", "a'b", "ñ"):
        with pytest.raises(ValueError):
            p.escribir(0, 2, malo)
    assert d.icon[0].valor == "7"
    p.pegar(0, 1, [["A", "'1'", "circuito"], ["B", "G2", ""]])
    assert [f.valor for f in d.icon] == ["'1'", "'G2'"] and not malos
    c = Planilla("CON", lambda: d)
    d.con = [FilaCon("K")]
    with pytest.raises(ValueError):
        c.escribir(0, 2, "ABC")
    assert texto_de("ABC") is None


@pytest.mark.parametrize("version", (34, 36))
def test_los_datos_del_equipo_se_cargan_una_sola_vez(version):
    d = Documento.abrir(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ejemplos", "SOBRECAR.json"))
    d.lugar.update(BARRA="70", BARRA2="80", BARRA3="90", ID="T1")
    r = generar(d, version)
    assert not r.mensajes
    dyr = r.dyr.split()
    assert dyr[:5] == ["70", "'USR3WT'", "80", "90", "'T1'"] and dyr[8:12] == ["2", "2", "0", "7"]
    assert [dyr.count(x) for x in ("70", "80", "90", "'T1'")] == [1] * 4
    assert "CALL BLQ_MIDE(2, CCTBUS1(ISLOT), CCTBUS2(ISLOT), CCTBUS3(ISLOT), CCTDVID(ISLOT)(1:2), " in r.codigo
    assert r.codigo.count("CCTDVID(ISLOT)") == r.codigo.count("CCTDVID(ISLOT)(1:2)")
    assert r.codigo.count("USE DYNAMICS, ONLY: CCTBUS1, CCTBUS2, CCTBUS3, CCTDVID") == 2           # la subrutina y su T-ENTRY
    d.icon.append(FilaIcon("EQ_ID", "1"))
    assert any("EQ_ID" in m.texto and m.nivel == "error" for m in generar(d, version).mensajes)
    d.icon.pop()
    d.clase = "OBAR"                          # una barra no lleva esos datos
    assert any("EQ_BARRA2" in m.texto for m in generar(d, version).mensajes)
