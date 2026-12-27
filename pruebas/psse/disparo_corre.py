# -*- coding: utf-8 -*-
"""Una corrida con dos máquinas, doble línea y una carga (barras 4021, 300 y 70: el número no es el índice), para comparar un disparo hecho por un modelo con el mismo hecho desde afuera.
   <python> disparo_corre.py VERSION DLL MODELOS.dyr SALIDA [maniobra externa en t = 1: maquina | rama | barra | vref | gref]"""
from __future__ import print_function
import csv
import os
import shutil
import sys

version, dll, dyr, sal = sys.argv[1:5]
fuera = sys.argv[5] if len(sys.argv) > 5 else ""
if version == "34":
    import psse34  # noqa: F401
else:
    import psse3606  # noqa: F401
import psspy
import dyntools

sal = os.path.abspath(sal)
psspy.psseinit(100)
for f in (psspy.report_output, psspy.progress_output, psspy.alert_output, psspy.prompt_output):
    f(2, sal + ".log", [0, 0])


def va(r, que):
    e = r[0] if isinstance(r, tuple) else r
    if e:
        print("ERROR %s en %s" % (e, que))
        sys.exit(2)


shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "disparo.raw"), sal + ".raw")
va(psspy.readrawversion(0, "33", sal + ".raw"), "raw")
psspy.fdns([0, 0, 0, 1, 1, 0, 0, 0])
psspy.fnsl([0, 0, 0, 1, 1, 0, 0, 0])
if psspy.solved():
    sys.exit("ERROR no converge")
for q, f in (("cong", lambda: psspy.cong(0)), ("conl1", lambda: psspy.conl(0, 1, 1, [0, 0], [100., 0., 0., 100.])),
             ("conl2", lambda: psspy.conl(0, 1, 2, [0, 0], [100., 0., 0., 100.])), ("conl3", lambda: psspy.conl(0, 1, 3, [0, 0], [100., 0., 0., 100.])),
             ("ordr", lambda: psspy.ordr(0)), ("fact", psspy.fact), ("tysl", lambda: psspy.tysl(0))):
    va(f(), q)
va(psspy.addmodellibrary(os.path.abspath(dll)), "dll")
todo = sal + ".dyr"
with open(todo, "w") as f:
    for m in "12":
        f.write("4021 'GENROU' %s 6.5 0.05 1.0 0.1 4.0 0.0 1.8 1.7 0.35 0.6 0.25 0.15 0.1 0.4 /\n" % m)
        f.write("4021 'SEXS' %s 0.1 10.0 100.0 0.05 0.0 5.0 /\n4021 'TGOV1' %s 0.05 0.5 1.0 0.0 2.1 7.0 0.2 /\n" % (m, m))
    f.write("300 'GENCLS' 1 0.0 0.0 /\n" + open(dyr).read())
va(psspy.dyre_new([1, 1, 1, 1], todo, "", "", ""), "dyre")
i, x = psspy.getdefaultint(), psspy.getdefaultreal()
psspy.dynamics_solution_param_2([200, i, i, i, i, i, i, i], [x, 0.0001, 0.005, x, x, x, x, x])
for m in "12":
    for q in (4, 5, 6, 7, 2, 3):
        va(psspy.machine_array_channel([-1, q, 4021], m, ""), "canal")
va(psspy.voltage_channel([-1, -1, -1, 70], ""), "tension")
for ck in "12":
    va(psspy.branch_p_channel([-1, -1, -1, 4021, 300], ck, ""), "rama")
va(psspy.strt_2([0, 1], sal + ".out"), "strt")
if psspy.okstrt():
    print("SOSPECHOSA")
psspy.run(0, 1.0, 0, 1, 0)
if fuera == "maquina":
    va(psspy.dist_machine_trip(4021, "2"), fuera)
elif fuera == "rama":
    va(psspy.dist_branch_trip(4021, 300, "2"), fuera)
elif fuera == "barra":
    va(psspy.dist_bus_trip(70), fuera)
elif fuera == "vref":
    va(psspy.increment_vref(4021, "2", 0.02), fuera)
elif fuera == "gref":
    va(psspy.increment_gref(4021, "2", 0.01), fuera)
psspy.run(0, 4.0, 0, 1, 0)
psspy.pssehalt_2()
_, ids, data = dyntools.CHNF(sal + ".out").get_data()
ks = sorted(k for k in ids if k != "time")
with open(sal + ".csv", "wb" if sys.version_info[0] == 2 else "w", **({} if sys.version_info[0] == 2 else {"newline": ""})) as f:
    w = csv.writer(f)
    w.writerow(["time"] + ["%s_%d" % (ids[k].split()[0], k) for k in ks])
    for n, t in enumerate(data["time"]):
        w.writerow([t] + [data[k][n] for k in ks])
