import os
import pytest
from src.loader import load_dataset

SAMPLE = """El Catalogo de Codigos Postales es un aviso
d_codigo|d_asenta|d_tipo_asenta|D_mnpio|d_estado
97000|Centro|Colonia|Mérida|Yucatán
1000|San Ángel  |Colonia|Álvaro Obregón|Ciudad de México
97000|CENTRO|Colonia|Mérida|Yucatán
abcde|Roto|Colonia|X|Y
97100||Colonia|Mérida|Yucatán
97200|Corta
97300|Norte|Colonia||Yucatán
"""


def write(tmp_path):
    p = tmp_path / "cp.txt"
    p.write_text(SAMPLE, encoding="latin-1")
    return str(p)


def test_load_keep(tmp_path):
    data, rep = load_dataset(write(tmp_path))
    assert rep.loaded == 3 and len(data) == 3
    assert data[1].cp == "01000" and data[1].colonia == "San Ángel"
    assert rep.cp_repaired == 1
    assert len(rep.rejected) == 4
    assert rep.total_rows == 7


def test_load_drop_duplicates(tmp_path):
    data, rep = load_dataset(write(tmp_path), duplicates="drop")
    assert len(data) == 2 and rep.duplicates == 1


def test_bad_policy(tmp_path):
    with pytest.raises(ValueError):
        load_dataset(write(tmp_path), duplicates="otra")


def test_no_header(tmp_path):
    p = tmp_path / "x.txt"
    p.write_text("hola\nmundo\n")
    with pytest.raises(ValueError):
        load_dataset(str(p))


REAL = os.path.join("Data", "CPdescarga.xls")


@pytest.mark.skipif(not os.path.exists(REAL), reason="dataset real no está en Data/")
def test_real_dataset():
    data, rep = load_dataset(REAL)
    assert rep.loaded + len(rep.rejected) == rep.total_rows
    assert len(data) > 150_000
