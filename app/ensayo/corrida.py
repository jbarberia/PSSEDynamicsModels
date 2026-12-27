# -*- coding: utf-8 -*-
"""Corre un ensayo sobre un caso chico (máquina, línea y barra infinita) en PSSE 34 (Python 2.7) o 36 (Python 3.14):

   <python> corrida.py VERSION DLL|- MODELO.dyr ENSAYO SALIDA [amp=0.02] [t=10] [dt=0.005] [p=80] [x=0.4] [h=4]

ENSAYO: flat | vref | gref | falla | vacio | aislado (ver __init__.py). p: MW, x: reactancia de la línea (pu, 100 MVA), h: inercia (s).
Escribe SALIDA.csv y SALIDA.log. Sale con 3 si las condiciones iniciales son sospechosas y con 2 si PSSE no pudo correr."""
from __future__ import print_function
import csv
import os
import sys

version, dll, dyr, evento, sal = sys.argv[1:6]
D = {"amp": None, "t": 10.0, "dt": 0.005, "p": 80.0, "x": 0.4, "h": 4.0}
for par in sys.argv[6:]:
    D[par.split("=")[0]] = float(par.split("=")[1])
AMP = D["amp"] if D["amp"] is not None else {"vref": 0.02, "gref": 0.005, "falla": 0.1, "vacio": 0.05, "aislado": 0.05}.get(evento, 0.0)
aqui = os.path.dirname(os.path.abspath(__file__))
if version == "34":
    import psse34  # noqa: F401
else:
    import psse3606  # noqa: F401
import psspy
import dyntools

sal, dyr = os.path.abspath(sal), os.path.abspath(dyr)
psspy.psseinit(100)
for f in (psspy.report_output, psspy.progress_output, psspy.alert_output, psspy.prompt_output):
    f(2, sal + ".log", [0, 0])


def va(r, que):
    e = r[0] if isinstance(r, tuple) else r
    if e:
        print("ERROR %s en %s" % (e, que))
        sys.exit(2)


with open(os.path.join(aqui, "caso.raw")) as f:
    red = f.read()
for viejo, nuevo in ((" 80.000,", " %.3f," % D["p"]), ("0.02,0.40,0.02", "0.02,%.5f,0.02" % D["x"])):
    if viejo not in red:
        sys.exit("ERROR el caso no tiene el dato que se cambia: " + viejo)
    red = red.replace(viejo, nuevo, 1)
with open(sal + ".raw", "w") as f:                 # una copia por corrida: PSSE la abre en forma exclusiva
    f.write(red)
va(psspy.readrawversion(0, "33", sal + ".raw"), "raw")
psspy.fdns([0, 0, 0, 1, 1, 0, 0, 0])
psspy.fnsl([0, 0, 0, 1, 1, 0, 0, 0])
if psspy.solved():
    print("ERROR el flujo no converge")
    sys.exit(2)
va(psspy.cong(0), "cong")
va(psspy.ordr(0), "ordr")
va(psspy.fact(), "fact")
va(psspy.tysl(0), "tysl")
if dll != "-":
    va(psspy.addmodellibrary(os.path.abspath(dll)), "dll")
todo = sal + ".dyr"
with open(todo, "w") as f:
    f.write("1 'GENROU' 1 6.5 0.05 1.0 0.1 %g 0.0 1.8 1.7 0.35 0.6 0.25 0.15 0.1 0.4 /\n2 'GENCLS' 1 0.0 0.0 /\n" % D["h"])
    f.write(open(dyr).read())
va(psspy.dyre_new([1, 1, 1, 1], todo, "", "", ""), "dyre")
i, x = psspy.getdefaultint(), psspy.getdefaultreal()
psspy.dynamics_solution_param_2([200, i, i, i, i, i, i, i], [x, 0.0001, D["dt"], x, x, x, x, x])
for q in (4, 5, 6, 7, 2, 3, 10, 12, 13):   # ETERM EFD PMECH SPEED PELEC QELEC VOTHSG VUEL VOEL
    va(psspy.machine_array_channel([-1, q, 1], "1", ""), "canal")
for tipo in ("EXC", "GOV", "STAB", "MINXL", "MAXXL"):
    for que, canal in (("STATE", psspy.state_channel), ("VAR", psspy.var_channel)):
        e, k = psspy.mdlind(1, "1", tipo, que)
        e2, n = psspy.mdlind(1, "1", tipo, "N" + que)
        for j in range(n or 0 if not e and not e2 and k else 0):
            canal([-1, k + j], "%s_%s%d" % (tipo, que, j))
ok = 0
if evento == "vacio":
    va(psspy.estr_open_circuit_test(1, AMP, sal + ".out"), "estr: la máquina no tiene excitación")
    va(psspy.erun(D["t"], 0, 1, 0), "erun")
elif evento == "aislado":
    va(psspy.gstr(1, 0.8, AMP, sal + ".out"), "gstr: la máquina no tiene gobernador")
    va(psspy.grun(D["t"], 0, 1, 0), "grun")
else:
    va(psspy.strt_2([0, 1], sal + ".out"), "strt")
    ok = psspy.okstrt()
    if ok:
        print("ERROR condiciones iniciales sospechosas (%s)" % ok)
    psspy.run(0, 1.0, 0, 1, 0)
    if evento == "vref":
        va(psspy.increment_vref(1, "1", AMP), "vref")
    elif evento == "gref":
        va(psspy.increment_gref(1, "1", AMP), "gref")
    elif evento == "falla":
        va(psspy.dist_bus_fault(1, 1, 0.0, [0.0, -2.0e9]), "falla")
        psspy.run(0, 1.0 + AMP, 0, 1, 0)
        psspy.dist_clear_fault(1)
    psspy.run(0, D["t"], 0, 1, 0)
psspy.pssehalt_2()
_, ids, data = dyntools.CHNF(sal + ".out").get_data()
ks = sorted(k for k in ids if k != "time")
with open(sal + ".csv", "wb" if sys.version_info[0] == 2 else "w", **({} if sys.version_info[0] == 2 else {"newline": ""})) as f:
    w = csv.writer(f)
    w.writerow(["time"] + [ids[k].split()[0] for k in ks])
    for n, t in enumerate(data["time"]):
        w.writerow([t] + [data[k][n] for k in ks])
print("OK" if not ok else "SOSPECHOSA")
sys.exit(3 if ok else 0)
