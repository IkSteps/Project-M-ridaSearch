"""Genera un CSV SUCIO a partir de Data/CPdescarga.xls para practicar la reparación.

    python tools/simular_csv_sucio.py                 # crea sucio.csv (≈5% de filas dañadas)
    python tools/simular_csv_sucio.py salida.csv 0.15 # 15% de filas dañadas
Después prueba:
    python -m src.cli check sucio.csv --rejected rechazadas.csv
    python -m src.cli repair sucio.csv limpio.csv
"""
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from src.loader import load_dataset  # noqa: E402


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "sucio.csv"
    rate = float(sys.argv[2]) if len(sys.argv) > 2 else 0.05
    data, _ = load_dataset(os.path.join(ROOT, "Data", "CPdescarga.xls"))
    rng = random.Random(7)
    lines = ["Catálogo de prueba (línea basura antes del encabezado)", "", "d_codigo;d_asenta;d_tipo_asenta;D_mnpio;d_estado"]
    for i in range(len(data)):
        r = data[i]
        cp, col, tipo, mun, est = r.cp, r.colonia, r.tipo, r.municipio, r.estado
        if rng.random() < rate:
            kind = rng.randrange(9)
            if kind == 0:
                cp = cp.lstrip("0") or cp            # CP sin cero inicial
            elif kind == 1:
                cp = "ABCDE"
            elif kind == 2:
                col = ""
            elif kind == 3:
                col = "  " + col.upper() + "   "
            elif kind == 4:
                mun = ""
            elif kind == 5:
                col = col.encode("utf-8").decode("latin-1")   # mojibake
            elif kind == 6:
                cp = cp + ".0"
            elif kind == 7:
                col = col + "\x00\x07"
            else:
                lines.append(cp + ";" + col)                  # fila truncada
                continue
        lines.append(";".join((cp, col, tipo, mun, est)))
        if rng.random() < rate / 5:
            lines.append("")                                  # línea en blanco
    with open(out, "wb") as f:
        f.write("\r\n".join(lines).encode("cp1252", errors="replace"))
    print(f"Archivo sucio creado: {out} ({len(lines)} líneas, codificación cp1252, delimitador ';')")


if __name__ == "__main__":
    main()
