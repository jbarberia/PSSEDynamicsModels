"""Verifica con cuentas propias las funciones de transferencia, a partir de las señales registradas con scopes por validar.py.
Integra cada bloque por separado con pasos finos y compara la salida.   py -3.14 pruebas/psse/funciones.py [carpeta]"""
import os
import sys

from validar import RAIZ, lee


def filtra(t, u, x0, f, y):
    """Integra dx/dt = f(x,u) con 20 subpasos por muestra; devuelve y(x,u)."""
    x, r = list(x0), [y(x0, u[0])]
    for a in range(1, len(t)):
        dt = (t[a] - t[a - 1]) / 20
        for k in range(20):
            v = u[a - 1] + (u[a] - u[a - 1]) * (k + 0.5) / 20
            d1 = f(x, v)
            d2 = f([p + dt / 2 * q for p, q in zip(x, d1)], v)
            x = [p + dt * q for p, q in zip(x, d2)]
        r.append(y(x, u[a]))
    return r


def main():
    dt = sys.argv[1] if len(sys.argv) > 1 else os.path.join(RAIZ, ".claude", "scratchpad", "psse")
    mal = 0
    for v in (34, 36):
        a, b = lee(os.path.join(dt, "AVRLAZO_vref_%d.csv" % v)), lee(os.path.join(dt, "AVRPID_vref_%d.csv" % v))
        # VAR en el orden de los scopes: AVRLAZO = PROPIA X ERR VR EFDX REAL ; AVRPID = ERR VR
        ta, tb = a["time"], b["time"]
        err, vr, efd, rea = (a["EXC_VAR%d" % n] for n in (2, 3, 4, 5))
        casos = [("PI    KP + KI/s", vr, filtra(ta, err, [vr[0]], lambda x, u: [20 * u], lambda x, u: x[0] + 50 * u)),
                 ("Washout  K s/(1+sT)", rea, filtra(ta, efd, [efd[0]], lambda x, u: [u - x[0]], lambda x, u: 0.02 * (u - x[0]))),
                 ("Integrador  1/(sT) con lazo KE", efd, filtra(ta, vr, [efd[0]], lambda x, u: [(u - x[0]) / 0.5], lambda x, u: x[0])),
                 ("PID   KP + KI/s + KD s/(1+sTD)", b["EXC_VAR1"], filtra(
                     tb, b["EXC_VAR0"], [b["EXC_VAR1"][0], 0.0], lambda x, u: [10 * u, (u - x[1]) / 0.05],
                     lambda x, u: x[0] + 40 * u + 5 / 0.05 * (u - x[1])))]
        for n, psse, yo in casos:
            rango = max(psse) - min(psse)
            e = 100 * max(abs(p - q) for p, q in zip(psse, yo)) / rango
            mal += e > 2
            print("%-9s PSSE %d  %-34s %7.3f %% de %.4f" % ("cumple" if e <= 2 else "NO CUMPLE", v, n, e, rango))
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
