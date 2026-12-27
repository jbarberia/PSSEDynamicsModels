.PHONY: editor pruebas psse

editor:
	py -3.14 main.py

pruebas:
	py -3.14 -m pytest -q pruebas

psse:
	py -3.14 pruebas/psse/validar.py
	py -3.14 pruebas/psse/funciones.py
