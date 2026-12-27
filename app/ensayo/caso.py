# -*- coding: utf-8 -*-
"""Caso chico para los modelos que no son de una máquina: máquina (1), barra infinita (2) y dos barras (3 y 4) con el equipo que se prueba.

    1 (máquina) --- 2 (infinita)      1 --- 3 --- 2      3 --- 4 --- 2

Sólo se agrega el equipo de la clase del modelo, porque PSSE exige un modelo dinámico para cada FACTS, línea de cc o shunt continuo."""

SECCIONES = ("CARGAS", "SHUNTS", "GENERADORES", "LINEAS", "TRANSFORMADORES", "AREAS", "CC", "VSC", "CORRECCION", "MTDC", "SECCIONES", "ZONAS",
             "INTERCAMBIOS", "PROPIETARIOS", "FACTS", "CONTROLADOS", "GNE", "INDUCCION")
NOMBRE = "EQUIPO"          # nombre de los equipos que se identifican así
EXTRA = {
    "EOL": {"GENERADORES": ["3,'1 ', 50.0, 10.0, 30.0, -30.0,1.04,0,60.0,0.0,0.8,0.0,0.0,1.0,1,100.0,55.0,0.0,1,1.0,0,1.0,0,1.0,0,1.0,1,1.0"]},
    "DC2": {"CC": ["'EQUIPO',1,2.0,50.0,100.0,0.0,0.0,0.1,'I',0.0,20,1.0",
                   "3,1,18.0,8.0,0.0,2.0,132.0,0.6,1.0,1.5,0.5,0.00625,0,0,0,'1 ',0.0",
                   "4,1,20.0,16.0,0.0,2.0,132.0,0.6,1.0,1.5,0.5,0.00625,0,0,0,'1 ',0.0"]},
    "VSC": {"VSC": ["'EQUIPO',1,0.5,1,1.0", "3,2,2,-40.0,1.0,0.0,0.0,0.0,80.0,1200.0,1.0,20.0,-20.0,0,100.0",
                    "4,1,2,100.0,1.0,0.0,0.0,0.0,80.0,1200.0,1.0,20.0,-20.0,0,100.0"]},
    "MTDC": {"MTDC": ["'EQUIPO',3,3,2,1,4,0.0,0",
                      "3,1,18.0,8.0,0.0,2.0,132.0,0.6,1.0,1.5,0.5,0.00625,40.0,1.0,0.1,1",
                      "1,1,18.0,8.0,0.0,2.0,132.0,0.6,1.0,1.5,0.5,0.00625,20.0,1.0,0.1,1",
                      "4,1,20.0,16.0,0.0,2.0,132.0,0.6,1.0,1.5,0.5,0.00625,100.0,1.0,0.0,1",
                      "1,3,1,1,'DC3         ',0,0.0,1", "2,1,1,1,'DC1         ',0,0.0,1", "3,4,1,1,'DC4         ',0,0.0,1",
                      "1,3,'1',1,1.0,0.0", "2,3,'1',1,1.0,0.0"]},
    "FACTS": {"FACTS": ["'EQUIPO',3,0,1,0.0,0.0,1.0,50.0,9999.0,0.9,1.1,1.0,0.0,0.05,100.0,1,0.0,0.0,0,0,''"]},
    "SHUNT": {"CONTROLADOS": ["3,2,0,1,1.01,1.01,0,100.0,'',20.0,1,60.0"]},
    "IND": {"INDUCCION": ["3,'1 ',1,1,0,1,1,1,1,1,20.0,132.0,1,15.0,0.8,1.0,1.0,1.0,1.0,0.01,0.1,3.0,0.02,0.1,999.0,999.0,0.0,1.0,0.0,1.2,0.0,0.0,0.0,1.0"]},
    "TRAFO2": {"TRANSFORMADORES": ["3,4,0,'1 ',1,1,1,0.0,0.0,2,'TRAFO       ',1,1,1.0", "0.0,0.1,100.0",
                                   "1.0,0.0,0.0,0.0,0.0,0.0,0,0,1.1,0.9,1.1,0.9,33,0,0.0,0.0,0.0", "1.0,0.0"]},
    "TRAFO3": {"TRANSFORMADORES": ["3,4,2,'1 ',1,1,1,0.0,0.0,2,'TRAFO3      ',1,1,1.0", "0.0,0.1,100.0,0.0,0.1,100.0,0.0,0.1,100.0,1.0,0.0"]
               + ["1.0,0.0,0.0,0.0,0.0,0.0,0,0,1.1,0.9,1.1,0.9,33,0,0.0,0.0,0.0"] * 3},
}
# segunda máquina en la barra 1, para la unidad de baja presión
EXTRA["XMAQ"] = {"GENERADORES": ["1,'2 ', 40.0, 0.0, 30.0, -30.0,1.02,0,60.0,0.0,0.25,0.0,0.0,1.0,1,100.0,55.0,0.0,1,1.0"]}
AUXILIAR = {"1": "DC2", "2": "MTDC", "3": "VSC", "4": "FACTS"}

_RAMA = {"BARRA": "3", "BARRA2": "4", "ID": "1"}
_LUGAR = {"MAQ": {"BARRA": "1"}, "XMAQ": {"BARRA": "1", "BARRA_LP": "1", "ID_LP": "2"}, "RAMA": _RAMA, "TRAFO2": _RAMA, "LINEA": dict(_RAMA, RS="1"),
          "TRAFO3": dict(_RAMA, BARRA3="2"), "MISC": {"INSTANCIA": "1"}}


def base(equipo):
    """Los equipos de los modelos de protección (MAQP, DC2P...) son los mismos."""
    return equipo[:-1] if equipo.endswith("P") else equipo


def lugar(equipo, tipo_aux="1"):
    """Dónde se conecta en este caso el modelo que se prueba: valores para el registro .dyr."""
    return dict({"BARRA": "3", "ID": "1", "NOMBRE": NOMBRE, "TIPO": tipo_aux, "PUNTO": "1"}, **_LUGAR.get(base(equipo), {}))


def red(equipo, tipo_aux="1"):
    """Equipo que tiene que haber en la red."""
    return AUXILIAR[tipo_aux] if equipo == "AUX" else base(equipo)


def texto(equipo, p=80.0, x=0.4):
    s = ["0, 100.00, 33, 0, 0, 50.00 / caso de prueba", "MAQUINA, BARRA INFINITA Y " + equipo, ""]
    s += ["%d,'%-12s', 132.0000,%d,1,1,1,1.00000,0.0000,1.1,0.9,1.1,0.9" % b for b in (
        (1, "GEN", 2), (2, "INF", 3), (3, "BARRA3", 2 if equipo == "EOL" else 1), (4, "BARRA4", 1))]
    s.append("0 / FIN DE BARRAS")
    d = {"CARGAS": ["3,'1 ',1,1,1,20.0,6.0,10.0,3.0,10.0,-3.0,1,1,0"],
         "GENERADORES": ["1,'1 ', %.3f, 10.000, 60.000, -60.000,1.02000,0,120.000,0.0,0.25,0.0,0.0,1.0,1,100.0,110.0,0.0,1,1.0" % p,
                         "2,'1 ', 0.000, 0.000, 9999.000, -9999.000,1.00000,0,10000.000,0.0,0.2,0.0,0.0,1.0,1,100.0,9999.0,-9999.0,1,1.0"],
         "LINEAS": ["%d,%d,'1 ', 0.01,%.5f,0.02,0,0,0,0,0,0,0,1,1,0.0,1,1.0" % r for r in (
             (1, 2, x), (1, 3, 0.2), (3, 2, 0.2), (3, 4, 0.1), (4, 2, 0.2))]}
    for k, v in EXTRA.get(equipo, {}).items():
        d[k] = d.get(k, []) + v
    for k in SECCIONES:
        s += d.get(k, []) + ["0 / FIN DE " + k]
    return "\n".join(s) + "\nQ\n"
