import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from models import PostalRecord

XLS_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Data", "CPdescarga.xls")


def load_all(path=XLS_PATH):
    # Cargador temporal de desarrollo (requiere: pip install xlrd).
    # Se reemplaza por el parser de Persona A cuando este listo.
    import xlrd
    wb = xlrd.open_workbook(path, on_demand=True)
    records = []
    for name in wb.sheet_names()[1:]:
        sheet = wb.sheet_by_name(name)
        for r in range(1, sheet.nrows):
            rec = PostalRecord.from_row(sheet.row_values(r))
            if rec.is_valid():
                records.append(rec)
        wb.unload_sheet(name)
    return records


def sample(records, n, seed=42):
    rng = random.Random(seed)
    copy = list(records)
    rng.shuffle(copy)
    return copy[:n]
