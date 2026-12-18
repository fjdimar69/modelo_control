"""Copia las primeras N líneas de un CSV a otro fichero.

Uso:  python head_csv.py entrada.csv salida.csv [N]
      (N = 100000 por defecto; la cabecera cuenta como una línea más)
"""
import sys
from itertools import islice


def main() -> None:
    
    entrada = "data\\EURUSD_ticks.csv"
    salida = "data\\EURUSD_ticks_recortado.csv"
    n = 100_000

    with open(entrada, "r", encoding="utf-8", newline="") as fin, \
         open(salida, "w", encoding="utf-8", newline="") as fout:
        cabecera = fin.readline()
        fout.write(cabecera)
        escritas = 0
        for linea in islice(fin, n):
            fout.write(linea)
            escritas += 1

    print(f"{escritas:,} líneas de datos (+ cabecera) -> {salida}")


if __name__ == "__main__":
    main()
