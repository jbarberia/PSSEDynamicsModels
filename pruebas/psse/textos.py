# -*- coding: utf-8 -*-
"""ICON de texto en PSSE 34 y 36: el .dyr se lee, PSSE lo vuelve a escribir (DYDA) y se lee de nuevo sin cambios; DOCU los muestra.
   py -3.14 pruebas/psse/textos.py"""
from __future__ import print_function
import os
import shlex
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
DIR = os.path.join(RAIZ, ".claude", "scratchpad", "textos")
ICONES = [("N1", "7"), ("ID", "'1'"), ("LARGO", "'ABC-EFG 1JKL'"), ("N2", "4021"), ("DOS", "'2 '"), ("N3", "-3"), ("FIN", "'X9'")]


def en_psse(version):
    if version == "34":
        import psse34  # noqa: F401
    else:
        import psse3606  # noqa: F401
    import psspy
    b = os.path.join(DIR, "t" + version)
    psspy.psseinit(50)
    for f in (psspy.progress_output, psspy.alert_output, psspy.prompt_output):
        f(2, b + ".log", [0, 0])
    psspy.report_output(2, b + ".rep", [0, 0])
    with open(os.path.join(RAIZ, "app", "ensayo", "caso.raw")) as f, open(b + ".raw", "w") as g:
        g.write(f.read())
    e = [psspy.readrawversion(0, "33", b + ".raw"), psspy.fnsl([0, 0, 0, 1, 1, 0, 0, 0]), psspy.cong(0), psspy.ordr(0), psspy.fact(), psspy.tysl(0),
         psspy.addmodellibrary(b + ".dll")]
    for n in "12":
        e += [psspy.dyre_new([1, 1, 1, 1], b + "_%d.dyr" % (int(n) - 1), "", "", ""), psspy.dyda(0, 1, [2, 1, 0], 0, b + "_%s.dyr" % n)]
    e += [psspy.docu(0, 1, [0, 3, 8]), psspy.strt_2([0, 1], b + ".out")]
    psspy.pssehalt_2()
    print(e)
    sys.exit(any(e))


def main():
    sys.path[:0] = [RAIZ, os.path.dirname(AQUI)]
    import modelos
    from app.ensayo import orden
    from app.fortran import generar
    from app.nucleo import FilaIcon
    if not os.path.isdir(DIR):
        os.makedirs(DIR)
    d = modelos.sexs("TEXTOS")
    d.icon = [FilaIcon(*x) for x in ICONES]
    x = d.agregar("FORTRAN", 60, 30, "USO", ENTRADAS="U", SALIDAS="Y", CALCULO="Y = U\nIF (LARGO /= 'ABC-EFG 1JKL' .OR. ID /= '1' .OR. DOS /= '2' .OR. N2 /= 4021) CALL AVISA('MAL LEIDO')")
    p = {q.nombre: (q.x, q.y) for q in x.puertos()}
    d.agregar("CONSTANTE", p["U"][0] - 3, p["U"][1], "UNO", VALOR="1.0")
    d.agregar("SCOPE", p["Y"][0], p["Y"][1], "VE")
    mal = 0
    for v in (34, 36):                                    # se compila de a una: PSSE usa una carpeta común
        r, b = generar(d, v), os.path.join(DIR, "t%d" % v)
        if not r.codigo:
            sys.exit(str(r.mensajes))
        with open(b + ".f90", "w") as f:
            f.write(r.codigo)
        with open(b + "_0.dyr", "w") as f:
            f.write("1 'GENROU' 1 6.5 0.05 1.0 0.1 4.0 0.0 1.8 1.7 0.35 0.6 0.25 0.15 0.1 0.4 /\n2 'GENCLS' 1 0.0 0.0 /\n" + r.dyr)
        q = subprocess.run([sys.executable, os.path.join(RAIZ, "app", "fortran", "compilar.py"), str(v), b + ".dll", b + ".f90"], capture_output=True)
        if q.returncode:
            sys.exit("No compila en %d\n%s" % (v, (q.stdout + q.stderr).decode(errors="replace")[-1500:]))
        for n in "12":
            if os.path.exists(b + "_%s.dyr" % n):
                os.remove(b + "_%s.dyr" % n)
        q = subprocess.run([orden(v, "-", "-", "flat", "-")[0], os.path.abspath(__file__), str(v)], capture_output=True, text=True, errors="replace", timeout=90)
        t = []
        for n in "012":
            try:
                with open(b + "_%s.dyr" % n) as f:
                    u = shlex.split(f.read().split("TEXTOS")[1].split("/")[0].lstrip("'"))
                    t.append([z.strip() if k < 6 + len(ICONES) else "%.6g" % float(z) for k, z in enumerate(u)])      # los CON, en simple precisión
            except (IndexError, IOError) as e:
                t.append(repr(e))
        with open(b + ".rep") as f, open(b + ".log") as g:
            rep, log = f.read(), g.read()
        bien = q.returncode == 0 and t[0] == t[1] == t[2] and "ABC-EFG 1JKL" in rep and "MAL LEIDO" not in log + rep
        mal += not bien
        print("%s PSSE %d: %s" % ("cumple   " if bien else "NO CUMPLE", v, " ".join(t[1]) if bien else (q.returncode, q.stdout[-200:], q.stderr[-300:], t, rep[-600:])))
    return mal


if __name__ == "__main__":
    sys.exit(en_psse(sys.argv[1]) if len(sys.argv) > 1 else main())
