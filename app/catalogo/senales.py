"""Señales de PSSE que un modelo de máquina puede leer o escribir, y clases de modelo.

En `lee`, {nombre} se reemplaza por el acceso del dialecto: EFD(MC) en PSSE 34 y GET_EFD(MC) en PSSE 36.
"""
from collections import OrderedDict, namedtuple

Senal = namedtuple("Senal", "descripcion lee referencia")
Salida = namedtuple("Salida", "descripcion conocida")
Clase = namedtuple("Clase", "descripcion ic salidas it", defaults=(0,))     # it = 2: se llama por el T-ENTRY, con la red resuelta

ENTRADAS = OrderedDict([
    ("ETERM", Senal("Tensión en bornes (pu)", "{ETERM}", False)),
    ("ECOMP", Senal("Tensión compensada (pu)", "{ECOMP}", False)),
    ("SPEED", Senal("Desvío de velocidad (pu)", "{SPEED}", False)),
    ("PELEC", Senal("Potencia activa (pu, base del sistema)", "{PELEC}", False)),
    ("QELEC", Senal("Potencia reactiva (pu, base del sistema)", "{QELEC}", False)),
    ("PELEC_MB", Senal("Potencia activa (pu, base de la máquina)", "{PELEC} * {SBASE} / {MBASE}", False)),
    ("QELEC_MB", Senal("Potencia reactiva (pu, base de la máquina)", "{QELEC} * {SBASE} / {MBASE}", False)),
    ("PMECH", Senal("Potencia mecánica (pu, base de la máquina)", "{PMECH}", False)),
    ("EFD", Senal("Tensión de campo (pu)", "{EFD}", False)),
    ("XADIFD", Senal("Corriente de campo (pu)", "{XADIFD}", False)),
    ("ANGLE", Senal("Ángulo del rotor (grados)", "{ANGLE}", False)),
    ("BSFREQ", Senal("Desvío de frecuencia en la barra de la máquina (pu)", "{BSFREQ}", False)),
    ("VOTHSG", Senal("Señal del estabilizador (pu)", "{VOTHSG}", False)),
    ("VUEL", Senal("Señal del limitador de subexcitación (pu)", "{VUEL}", False)),
    ("VOEL", Senal("Señal del limitador de sobreexcitación (pu)", "{VOEL}", False)),
    ("VREF", Senal("Referencia de tensión: se despeja al inicializar", "{VREF}", True)),
    ("GREF", Senal("Referencia del gobernador: se despeja al inicializar", "{GREF}", True)),
])

# conocida: su valor inicial ya está calculado por PSSE cuando el modelo arranca
SALIDAS = OrderedDict([
    ("EFD", Salida("Tensión de campo (pu)", True)),
    ("PMECH", Salida("Potencia mecánica (pu, base de la máquina)", True)),
    ("VOTHSG", Salida("Señal del estabilizador (pu)", False)),
    ("VUEL", Salida("Señal del limitador de subexcitación (pu)", False)),
    ("VOEL", Salida("Señal del limitador de sobreexcitación (pu)", False)),
])

CLASES = OrderedDict([
    ("EXC", Clase("Sistema de excitación", 4, ("EFD",))),
    ("GOV", Clase("Turbina y gobernador", 5, ("PMECH",))),
    ("STAB", Clase("Estabilizador", 3, ("VOTHSG",))),
    ("UEL", Clase("Limitador de subexcitación", 9, ("VUEL",))),
    ("OEL", Clase("Limitador de sobreexcitación", 10, ("VOEL",))),
    ("REL", Clase("Relé o protección de máquina", 505, (), 2)),
])
