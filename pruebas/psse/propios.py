"""Verifica en PSSE 34 y 36 el Fortran del usuario y la versión de ensayo.   py -3.14 pruebas/psse/propios.py [carpeta]

1. Un relé (T-ENTRY) y un estabilizador (MODE 3) que hacen una maniobra en t = 1 s, contra la misma maniobra hecha desde afuera.
2. Una señal perturbada en la red contra el escalón de VREF de PSSE.
3. El modelo solo contra cuentas propias, sin que la máquina se mueva."""
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import validar  # noqa: F401  (agrega las rutas)
from validar import AQUI, PY, RAIZ, corre, lee
from app.fortran import generar
import modelos as M

ACCIONES = {"maquina": "CALL DIST_MACHINE_TRIPAPI(4021, '2', IERR)", "rama": "psspy.dist_branch_trip(4021,300,r\"\"\"2\"\"\")", "barra": "BAT_DIST_BUS_TRIP,70"}


def main():
    dt = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(RAIZ, ".claude", "scratchpad", "psse"))
    os.makedirs(dt, exist_ok=True)
    reles = {}
    for n, a in ACCIONES.items():
        reles["RT%s" % n[:3].upper()] = n, M.rele("RT%s" % n[:3].upper(), "REL", a, "0.5", "1.0")
        reles["RM%s" % n[:3].upper()] = n, M.rele("RM%s" % n[:3].upper(), "STAB", a, "0.5", "1.0")
    sexs = M.sexs("MISEXS")
    ensayos = {"solo": dict(senal=1, solo=1, forma="escalon", amp=0.01), "red": dict(senal=1, solo=0, forma="escalon", amp=0.02),
               "seno": dict(senal=4, solo=1, forma="seno", amp=0.005, par=2.0), "pulso": dict(senal=1, solo=1, forma="pulso", amp=0.01, par=0.5),
               "rampa": dict(senal=1, solo=1, forma="rampa", amp=0.01, par=2.0)}
    dlls = {}
    for v in (34, 36):
        fuentes, cambio = [], False
        for d, p in [(d, None) for _, d in reles.values()] + [(sexs, ensayos["solo"])]:
            r = generar(d, v, p, None if p else {"BARRA": "4021"})
            if not r.codigo:
                sys.exit("%s: %s" % (d.nombre, r.mensajes))
            f = os.path.join(dt, "prop_%s_%d.f90" % (d.nombre, v))
            fuentes.append(f)
            if not os.path.isfile(f) or open(f).read() != r.codigo:
                cambio = True
                open(f, "w").write(r.codigo)
            open(os.path.join(dt, "prop_%s.dyr" % d.nombre), "w").write(r.dyr)
        dlls[v] = os.path.join(dt, "prop%d" % v, "prop%d.dll" % v)
        if cambio or not os.path.isfile(dlls[v]):
            rc, t = corre(["py", "-3.14", os.path.join(RAIZ, "app", "fortran", "compilar.py"), str(v), dlls[v]] + fuentes)
            if rc:
                os.remove(fuentes[0])
                sys.exit("No compila en %d\n%s" % (v, "\n".join(x for x in t.splitlines() if "error" in x.lower())))
    for n, p in ensayos.items():
        open(os.path.join(dt, "prop_e_%s.dyr" % n), "w").write(generar(sexs, 36, p).dyr)
    open(os.path.join(dt, "prop_e_con.dyr"), "w").write(generar(sexs, 36, dict(senal=0, solo=1, amp=0.0)).dyr)
    open(os.path.join(dt, "prop_std.dyr"), "w").write("1 'SEXS' 1 0.1 10.0 100.0 0.05 0.0 5.0 /\n")

    tareas = {}
    for v in (34, 36):
        dis = [os.path.join(AQUI, "disparo_corre.py"), str(v), dlls[v]]
        cor = [os.path.join(RAIZ, "app", "ensayo", "corrida.py"), str(v)]
        nada = os.path.join(dt, "prop_nada.dyr")
        open(nada, "w").write("")
        for n in reles:
            tareas[n, v] = dis + [os.path.join(dt, "prop_%s.dyr" % n)]
        for n in ACCIONES:
            tareas["ext_" + n, v] = dis + [nada, None, n]
        for n, p in ensayos.items():
            tareas["e_" + n, v] = cor + [dlls[v], os.path.join(dt, "prop_e_%s.dyr" % n), "senal", None, "t=4", "dt=0.001" if p["solo"] else "dt=0.005"] + (
                ["corte=1.5"] if n == "pulso" else [])
        tareas["e_con", v] = cor + [dlls[v], os.path.join(dt, "prop_e_con.dyr"), "senal", None, "t=4", "dt=0.001", "amp=0.5", "con=4", "tipo=EXC",
                                    "modelo=MISEXS"]        # EMIN: 0 -> 0,5: no tiene que mover nada
        tareas["e_ka", v] = cor + [dlls[v], os.path.join(dt, "prop_e_con.dyr"), "senal", None, "t=4", "dt=0.001", "amp=10", "con=2", "tipo=EXC",
                                   "modelo=MISEXS"]         # KA: 100 -> 110
        tareas["vref", v] = cor + ["-", os.path.join(dt, "prop_std.dyr"), "vref", None, "t=4", "amp=0.02"]

    def una(k):
        sal = os.path.join(dt, "prop_%s_%d" % k)
        if os.path.exists(sal + ".csv"):
            os.remove(sal + ".csv")
        a = [sal if x is None else x for x in tareas[k]] + ([] if None in tareas[k] else [sal])
        return corre(PY[k[1]] + a)
    with ThreadPoolExecutor(8) as ex:
        res = dict(zip(tareas, ex.map(una, tareas)))
    mal = 0
    D = {}
    for k, (rc, t) in res.items():
        if rc:
            mal += 1
            print("NO CORRE", k, [x for x in t.splitlines() if x.strip()][-1:])
        else:
            D[k] = lee(os.path.join(dt, "prop_%s_%d.csv" % k))

    def informa(ok, texto):
        nonlocal mal
        mal += not ok
        print("%-9s %s" % ("cumple" if ok else "NO CUMPLE", texto))

    def dif(a, b, desde=1.01):
        A, B = ({round(t, 4): i for i, t in enumerate(x["time"])} for x in (a, b))
        ts = [t for t in A if t in B and t > desde]
        com = [c for c in a if c in b and c != "time" and not c.startswith(("EXC_", "STAB_"))]
        return max((100 * max(abs(a[c][A[t]] - b[c][B[t]]) for t in ts) / max(max(b[c]) - min(b[c]), 0.01), c) for c in com)
    if mal:
        return 1
    for v in (34, 36):
        for n, (accion, _) in reles.items():
            e = dif(D[n, v], D["ext_" + accion, v])
            informa(e[0] < 0.1, "PSSE %d  %-7s desde %-8s contra la maniobra externa  %.4f %% %s" % (
                v, accion, "T-ENTRY" if n.startswith("RT") else "MODE 3", *e))
        e = dif(D["e_red", v], D["vref", v])
        informa(e[0] < 0.5, "PSSE %d  escalón sumado a VREF en la red, contra el de PSSE sobre SEXS  %.4f %% %s" % (v, *e))
        for n in ("solo", "seno", "pulso", "rampa", "con", "ka"):
            a = D["e_" + n, v]
            mov = max(max(a[c]) - min(a[c]) for c in a if c[:4] in ("ETRM", "SPD", "POWR", "PMEC", "EFD", "EFD["))
            informa(mov < 1e-4, "PSSE %d  %-5s modelo solo: la máquina no se mueve (%.1e)" % (v, n, mov))
            t, u, y = a["time"], a["EXC_VAR4"], a["EXC_VAR6"]     # VAR0 el scope; 1..6 VREF VC VS SUM1 LDLG1 LAG1
            ka = [110.0 if n == "ka" and x > 1.0 + 1e-6 else 100.0 for x in t]
            pares = list(zip(u, ka))
            yo = _sexs(t, pares, y[0])
            r = max(max(y) - min(y), 0.05)
            e = 100 * max(abs(p - q) for p, q in zip(y, yo)) / r
            informa(e < 2 and (n == "con" or max(y) - min(y) > 0.05), "PSSE %d  %-5s salida contra cuentas propias  %.3f %% de %.3f" % (v, n, e, r))
    print("TODO CUMPLE" if not mal else "%d no cumplen" % mal)
    return 1 if mal else 0


def _sexs(t, u, y0):
    """(1+s)/(1+10s) y 100/(1+0,05s) con topes 0 y 5, con pasos finos."""
    x1, x2, r = u[0][0], y0, []
    for a in range(len(t)):
        if a:
            h = (t[a] - t[a - 1]) / 20
            for k in range(20):
                e = u[a - 1][0] + (u[a][0] - u[a - 1][0]) * (k + 0.5) / 20
                w = x1 + (e - x1) * 0.1
                x1 += h * (e - x1) / 10
                x2 = min(5.0, max(0.0, x2 + h * (u[a][1] * w - x2) / 0.05))
        r.append(x2)
    return r


if __name__ == "__main__":
    sys.exit(main())
