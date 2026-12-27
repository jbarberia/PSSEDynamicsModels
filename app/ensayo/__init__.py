"""Ensayos del modelo compilado en PSSE. Cada corrida es un proceso aparte, con el Python de su versión."""
import csv
import os
import sys
from collections import OrderedDict, namedtuple

Ensayo = namedtuple("Ensayo", "titulo ayuda amplitud unidad clases")
TODAS = ("EXC", "GOV", "STAB", "UEL", "OEL", "REL")
ENSAYOS = OrderedDict([
    ("senal", Ensayo("Perturbar señal, VAR o CON", "Suma la perturbación a lo elegido desde t = 1 s. Con «modelo solo» las entradas "
                     "quedan en su valor inicial y la salida no va a la máquina", 0.02, "", TODAS)),
    ("vref", Ensayo("Escalón de VREF, en red", "Suma la amplitud a la referencia de tensión en t = 1 s", 0.02, "pu", ("EXC", "STAB", "UEL", "OEL"))),
    ("vacio", Ensayo("Escalón de VREF, en vacío", "Ensayo de PSSE (ESTR): máquina desconectada, escalón en t = 0", 0.05, "pu", ("EXC",))),
    ("gref", Ensayo("Escalón de GREF, en red", "Suma la amplitud a la referencia del gobernador en t = 1 s", 0.002, "pu", ("GOV",))),
    ("aislado", Ensayo("Escalón de carga, máquina aislada", "Ensayo de PSSE (GSTR): arranca al 80 % y suma la amplitud de carga en t = 0", 0.05, "pu", ("GOV",))),
    ("falla", Ensayo("Falla trifásica en bornes", "Falla franca en t = 1 s; la amplitud es la duración", 0.1, "s", TODAS)),
    ("flat", Ensayo("Régimen permanente", "Sin perturbación: nada se tiene que mover", 0.0, "", TODAS)),
])
# modelos que acompañan al que se prueba, según su clase
ACOMPANAN = {"EXC": "", "GOV": "", "STAB": "1 'SEXS' 1 0.1 10.0 100.0 0.05 0.0 5.0 /\n",
             "UEL": "1 'SEXS' 1 0.1 10.0 100.0 0.05 0.0 5.0 /\n", "OEL": "1 'SEXS' 1 0.1 10.0 100.0 0.05 0.0 5.0 /\n",
             "REL": "1 'SEXS' 1 0.1 10.0 100.0 0.05 0.0 5.0 /\n"}
AQUI = os.path.dirname(os.path.abspath(__file__))


def orden(version, dll, dyr, ensayo, salida, **datos):
    """Programa y argumentos de una corrida. El Python de 34 se puede cambiar con la variable PSSE34_PYTHON."""
    py = os.environ.get("PSSE34_PYTHON", r"C:\Python27\python.exe") if version == 34 else sys.executable
    return py, [os.path.join(AQUI, "corrida.py"), str(version), dll or "-", dyr, ensayo, salida] + [
        "%s=%s" % x for x in sorted(datos.items())]


def leer(ruta):
    with open(ruta) as f:
        filas = list(csv.reader(f))
    datos = [[float(x) for x in fila] for fila in filas[1:]]
    return OrderedDict((n, [d[i] for d in datos]) for i, n in enumerate(filas[0]))


def medidas(t, y, t0):
    """Respuesta a un escalón aplicado en t0: inicial, final, sobrepico (%), subida 10-90 % (s) y establecimiento al 5 % (s)."""
    antes = [b for a, b in zip(t, y) if a < t0 - 1e-6] or y[:1]
    ini, fin = antes[-1], y[-1]
    d = fin - ini
    r = OrderedDict([("inicial", ini), ("final", fin), ("sobrepico", None), ("subida", None), ("establecimiento", None)])
    if abs(d) < 1e-5 * max(1.0, abs(ini)):
        return r
    z = [(a - t0, (b - ini) / d) for a, b in zip(t, y) if a >= t0 - 1e-6]
    r["sobrepico"] = max(0.0, 100 * (max(b for _, b in z) - 1))
    a10 = next((a for a, b in z if b >= 0.1), None)
    a90 = next((a for a, b in z if b >= 0.9), None)
    r["subida"] = a90 - a10 if a90 is not None and a10 is not None else None
    fuera = [a for a, b in z if abs(b - 1) > 0.05]
    r["establecimiento"] = fuera[-1] if fuera else 0.0
    return r
