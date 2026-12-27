"""Editor gráfico de modelos dinámicos para PSSE 34 y 36.   py -3.14 main.py [modelo.json ...]"""
import sys
import traceback

from PyQt5.QtWidgets import QApplication, QMessageBox

from app.interfaz.ventana import Ventana


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    v = Ventana()

    def falla(tipo, valor, traza):
        """Un error del programa se muestra; no cierra el editor ni pierde lo dibujado."""
        texto = "".join(traceback.format_exception(tipo, valor, traza))
        sys.stderr.write(texto)
        QMessageBox.critical(v, "Error del programa", texto[-1500:])
    sys.excepthook = falla
    for ruta in sys.argv[1:]:
        v.abrir(ruta)
    v.show()
    if v.pagina:
        v.pagina.lienzo.ver_todo()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
