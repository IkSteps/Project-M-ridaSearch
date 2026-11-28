from src.models import PostalRecord, normalize_cp, normalize_text


def test_normalize_text():
    assert normalize_text("  Ánimas   NORTE ") == "animas norte"
    assert normalize_text("") == ""
    assert normalize_text("Peñón") == "penon"


def test_normalize_cp():
    assert normalize_cp("1000") == "01000"
    assert normalize_cp(" 97000 ") == "97000"
    assert normalize_cp("") is None
    assert normalize_cp("123456") is None
    assert normalize_cp("12a45") is None


def test_record():
    r = PostalRecord("01000", "San Ángel", "Colonia", "Álvaro Obregón", "Ciudad de México")
    assert r.cp_int == 1000
    assert r.colonia_norm == "san angel"
