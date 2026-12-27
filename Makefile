.PHONY: clean

test: clean
	python main.py

clean:
	rm -rf *__pycache__ *.pyc
