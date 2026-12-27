"""Temporizadores: qué se admite, cómo se genera y los lazos con su propia salida. El funcionamiento se mide en psse/timers.py."""
import modelos
import pytest

from app.catalogo import TIMERS
from app.fortran import generar
from app.nucleo import Documento, FilaIcon
from app.nucleo.convertir import convertir
from app.nucleo.redes import Redes
from app.nucleo.tipos import tipos

V = pytest.mark.parametrize("version", (34, 36))


def hacer(**k):
    return modelos.timers("PLC", set_=[(0.1, 0.6)], reset=[(0.5, 0.7)], **k)


def errores(d):
    return " | ".join(m.texto for m in generar(d, 36).mensajes if m.nivel == "error")


def suelto(tipo="TON", **p):
    d = Documento("PLC", "OBAR")
    d.agregar("TIMER", 0, 0, "T1", TIPO=tipo, **p)
    q = {x.nombre: (x.x, x.y) for x in d.componentes["T1"].puertos()}
    d.agregar("CONSTANTE", q["SET"][0] - 3, q["SET"][1], "UNO", VALOR="1.0")
    d.agregar("SCOPE", q["Q"][0], q["Q"][1], "SAL")
    d.ordenar_var()
    return d, q


@V
def test_todos_juntos(version):
    d = hacer()
    r = generar(d, version)
    assert not r.mensajes, r.mensajes
    assert all("CALL BLQ_%s(3, V_ONDA__SET" % t in r.codigo for t in TIMERS)
    assert "R = .FALSE." in r.codigo and "CALL BLQ_SOLO(2, V_ONDA__SET, (V_SOLO__Q), V_SOLO__Q" in r.codigo
    assert sum(v.startswith("TP.") for v in d.orden_var) == len(TIMERS["TP"]) + 1


@V
@pytest.mark.parametrize("tipo", TIMERS)
def test_reset_y_et_sin_conectar(version, tipo):
    r = generar(suelto(tipo)[0], version)
    assert not r.mensajes and "CALL BLQ_T1(2, V_UNO, 0.0, V_T1__Q, V_T1__ET)" in r.codigo


def test_set_sin_conectar_y_reset_con_un_cable_en_el_aire():
    d, q = suelto()
    del d.componentes["UNO"]
    assert "SET no recibe" in errores(d)
    d, q = suelto()
    d.conectar((q["RESET"][0] - 5, q["RESET"][1]), q["RESET"])
    assert "RESET no recibe" in errores(d)


def test_pt():
    assert "PT no puede ser negativo" in errores(suelto(PT="-1")[0])
    assert "NADA" in errores(suelto(PT="NADA")[0])
    r = generar(hacer(pt="2*PT + 0.1"), 36)                    # el nombre del dato puede ser igual al del parámetro
    assert "PT = 2.0 * GET_CON(J) + 0.1" in r.codigo
    d, q = suelto(PT="N")
    d.icon = [FilaIcon("N", "'A'")]
    assert "es un texto" in errores(d)


@V
@pytest.mark.parametrize("tipo", TIMERS)
def test_q_vuelve_a_set(version, tipo):
    d, q = suelto(tipo)
    del d.componentes["UNO"]
    d.conectar(q["Q"], (q["Q"][0], -6), (q["SET"][0], -6), q["SET"])
    r = generar(d, version)
    assert not [m for m in r.mensajes if m.nivel == "error"], r.mensajes
    assert "S = SET > 0.5" not in r.codigo


def test_dos_temporizadores_en_lazo():
    d = Documento("PLC", "OBAR")
    for t, y in (("T1", 0), ("T2", 20)):
        for p in d.agregar("TIMER", 0, y, t).puertos():
            n = {"T1Q": "A", "T2SET": "A", "T2Q": "B", "T1RESET": "B", "T1SET": "UNO"}.get(t + p.nombre)
            if n:
                d.agregar("ETIQUETA", p.x, p.y, "E_%s_%s" % (t, p.nombre), NOMBRE=n)
    d.agregar("CONSTANTE", -40, 0, "UNO", VALOR="1.0")
    p, = d.componentes["UNO"].puertos()
    d.agregar("ETIQUETA", p.x, p.y, "E_UNO", NOMBRE="UNO")
    d.ordenar_var()
    r = generar(d, 36)
    assert r.codigo and not r.mensajes
    assert r.codigo.count("R = .FALSE.") == 2                   # sólo T1, en las dos subrutinas del modelo


def test_un_retardo_corta_el_lazo_y_el_reset_sigue_siendo_inmediato():
    d, q = suelto()
    d.agregar("RETARDO", 0, 20, "LAG", K="1.0", T="0.1")
    p = {x.nombre: (x.x, x.y) for x in d.componentes["LAG"].puertos()}
    for n, xy in (("A", q["Q"]), ("A", p["E1"]), ("B", p["S"]), ("B", q["RESET"])):
        d.agregar("ETIQUETA", xy[0], xy[1], "E%d" % len(d.componentes), NOMBRE=n)
    r = generar(d, 36)
    assert r.codigo and "R = .FALSE." not in r.codigo


def test_adentro_de_un_bloque():
    d, q = suelto()
    b = convertir(d, ["T1"], "ESPERA")
    r = generar(d, 36)
    assert r.codigo and "SUBROUTINE BLQ_%s_T1(" % b.id in r.codigo and any(v.endswith("T1.INI") for v in d.orden_var)


def test_sin_salida_no_alcanza_con_un_temporizador():
    d, _ = suelto()
    e = Documento.de_dict(dict(d.a_dict(), clase="STAB"))
    assert "ninguna salida" in errores(e)


# ---- enteros y reales en los cables ----------------------------------------------------------------------------------
def lleva(d, id, p="S"):
    r = Redes(d)
    return tipos(d, r).get(r.red_de[(id, p)], "REAL")


@V
def test_digital(version):
    d = modelos.digital()
    r = generar(d, version)
    assert not r.mensajes, r.mensajes
    assert "V_N_TRUNCA = INT(V_ONDA__X)" in r.codigo and "V_SUMA = REAL(V_N_REDONDEA) - REAL(V_TRES)" in r.codigo
    assert "INTEGER, INTENT(INOUT) :: MITAD" in r.codigo and "VECES = NINT(" in r.codigo
    assert [lleva(d, x) for x in ("N_ABAJO", "VUELVE", "BAR", "TRES", "CIR", "BREAL")] == ["ENTERO", "REAL", "ENTERO", "ENTERO", "TEXTO", "REAL"]
    assert lleva(d, "CUENTA", "MITAD") == "ENTERO" and lleva(d, "ONDA", "X") == "REAL"
    p = generar(d, version, dict(senal=1, solo=1, forma="escalon", amp=1.0))
    assert p.codigo and not [n for n, _ in p.senales if n.startswith(("N_", "TRES", "BAR", "CUENTA"))]


def cadena(*bloques):
    """CONSTANTE -> bloque -> ... -> SCOPE"""
    d = Documento("X", "OBAR")
    d.agregar("CONSTANTE", 0, 0, "CTE", VALOR="2.6")
    x = 3
    for i, (t, q) in enumerate(bloques):
        c = d.agregar(t, x + 20 * (i + 1), 0, "B%d" % i, **q)
        e, s = ([(p.x, p.y) for p in c.puertos() if p.sentido == k] for k in "ES")
        d.conectar(((3, 0) if not i else ant), e[0])
        ant = s[0]
    d.agregar("SCOPE", ant[0], ant[1], "SAL")
    d.ordenar_var()
    return d


def test_un_real_no_entra_donde_va_un_entero():
    f = ("FORTRAN", dict(ENTRADAS="N", SALIDAS="Y", ENTEROS="N", CALCULO="Y = N"))
    assert "la entrada N es entera y le llega un real" in errores(cadena(f))
    assert not errores(cadena(("A_ENTERO", {}), f))


def test_conversiones_de_mas_y_enteros_mal_puestos():
    assert any("ya es un entero" in m.texto for m in generar(cadena(("A_ENTERO", {}), ("A_ENTERO", {})), 36).mensajes)
    assert any("ya es un real" in m.texto for m in generar(cadena(("A_REAL", {})), 36).mensajes)
    assert "«Z» está entre los enteros" in errores(cadena(("FORTRAN", dict(ENTRADAS="U", SALIDAS="Y", ENTEROS="Z", CALCULO="Y = U"))))
    d = cadena(("A_REAL", {}))
    d.componentes["CTE"].params["TIPO"] = "ENTERO"
    assert "no es un entero" in errores(d)
    d.componentes["CTE"].params["VALOR"] = "4"
    assert "V_CTE = 4" in generar(d, 36).codigo and not generar(d, 36).mensajes


def test_un_entero_para_una_rutina_de_psse():
    f = ("FORTRAN", dict(ENTRADAS="NB", SALIDAS="P", CALCULO="CALL MACDAT(NB, '1', 'P', P, IERR)"))
    assert "Real a entero" in errores(cadena(f))
    assert not errores(cadena(("A_ENTERO", {}), f))


def test_se_despeja_hacia_atras_por_las_conversiones():
    d = modelos.sexs()
    s = d.componentes["VREF"]
    d.agregar("REFERENCIA", s.x - 60, s.y + 40, "REFE")
    p = d.componentes["REFE"].puertos()[0]
    d.agregar("A_ENTERO", p.x + 3, p.y, "ENT1")
    d.agregar("A_REAL", p.x + 9, p.y, "REA1")
    d.agregar("GANANCIA", p.x + 15, p.y, "GAN9", K="0.001")
    q = d.componentes["GAN9"].puertos()
    del d.componentes["VREF"]
    d.agregar("ETIQUETA", next(x.x for x in q if x.nombre == "S"), p.y, "EA", NOMBRE="REFER")
    d.agregar("ETIQUETA", s.puertos()[0].x, s.puertos()[0].y, "EB", NOMBRE="REFER")
    d.ordenar_var()
    c = generar(d, 36).codigo
    assert "V_REA1 = V_GAN9 / 0.001" in c and "V_ENT1 = NINT(V_REA1)" in c and "V_REFE = REAL(V_ENT1)" in c


def test_el_tipo_se_ve_a_traves_de_un_bloque_propio():
    d = cadena(("A_ENTERO", {}), ("A_REAL", {}))
    b = convertir(d, ["B0"], "MIO")
    assert lleva(d, b.id, b.puertos()[-1].nombre) == "ENTERO"
    assert generar(d, 36).codigo


# ---- mensajes --------------------------------------------------------------------------------------------------------
def con_formato(t, **q):
    d = modelos.digital()
    d.componentes["SUBE"].params.update(dict(FORMATO=t), **q)
    return d


@pytest.mark.parametrize("t,sale", [
    ("{X}", "TXT_REAL(X, -1)"), ("{ x : .2f }", "TXT_REAL(X, 2)"), ("{N}", "TXT_ENTERO(N)"), ("{N:1}", "TXT_REAL(REAL(N), 1)"), ("{CKT}", "TRIM(CKT)"),
    ("{CK}{NBAR}{IMAX:.0}", "TRIM(CK) // TXT_ENTERO(NBAR) // TXT_REAL(IMAX, 0)"), ("{MAQUINA}", "TRIM(MAQUINA)"),
    ("tensión ¡ojo! it's", "'tension ojo! it''s'")])
def test_formato(t, sale):
    r = generar(con_formato(t), 36)
    assert not [m for m in r.mensajes if m.nivel == "error"], r.mensajes
    assert "CALL AVISA(%s)" % sale in r.codigo


@pytest.mark.parametrize("t,texto", [("{NADA}", "«NADA» no es una entrada"), ("{X", "no se entiende"), ("x}", "no se entiende"), ("", "está vacío"),
                                     ("{CKT:.2}", "no lleva decimales"), ("{X:.12}", "no se entiende")])
def test_formato_malo(t, texto):
    assert texto in errores(con_formato(t))


def test_mensaje_renombrar_y_bloque():
    d = con_formato("NBAR vale {NBAR} e {IMAX:.1}")
    d.renombrar_fila(d.icon[0], "OTRA")
    assert d.componentes["SUBE"].params["FORMATO"] == "NBAR vale {OTRA} e {IMAX:.1}"
    b = convertir(d, ["SUBE"], "AVISO")
    r = generar(d, 36)
    assert not [m for m in r.mensajes if m.nivel == "error"], r.mensajes
    assert {p.nombre for p in b.bloque.parametros} == {"OTRA", "IMAX"} and "TXT_ENTERO(OTRA)" in r.codigo


def test_un_texto_no_activa():
    d = cadena(("A_REAL", {}))
    d.componentes["CTE"].params["VALOR"] = "'A'"
    d.agregar("MENSAJE", 9, 20, "M1", ENTRADAS="", FORMATO="hola")
    p = d.componentes["M1"].puertos()[0]
    d.conectar((3, 0), (3, 20), (p.x, p.y))
    assert "es un texto" in errores(d)


def test_txt_en_un_bloque_de_fortran():
    r = generar(modelos.rele(accion="CALL AVISA('V = ' // TXT_REAL(V, 3))"), 36)
    assert "FUNCTION TXT_REAL" in r.codigo
    assert "FUNCTION TXT_REAL" not in generar(modelos.rele(), 36).codigo
