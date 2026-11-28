import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from models import PostalRecord, normalize_cp

XLS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Data", "CPdescarga.xls")


def _clean(value):
    return " ".join(str(value).split())


def load_all(path=XLS_PATH):
    # Cargador de desarrollo para benchmarks (requiere xlrd). La app usa el parser de Persona A.
    import xlrd
    wb = xlrd.open_workbook(path, on_demand=True)
    records = []
    for name in wb.sheet_names()[1:]:
        sheet = wb.sheet_by_name(name)
        for r in range(1, sheet.nrows):
            row = sheet.row_values(r)
            cp = normalize_cp(_clean(row[0]))
            colonia = _clean(row[1])
            municipio = _clean(row[3])
            estado = _clean(row[4])
            if cp is None or colonia == "" or municipio == "" or estado == "":
                continue
            records.append(PostalRecord(cp, colonia, _clean(row[2]), municipio, estado))
        wb.unload_sheet(name)
    return records


def sample(records, n, seed=42):
    rng = random.Random(seed)
    copy = list(records)
    rng.shuffle(copy)
    return copy[:n]
