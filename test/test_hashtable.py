import os
import pytest
from src.indexes import HashTable, fnv1a, build_cp_index


def test_fnv1a_known_values():
    assert fnv1a("") == 2166136261
    assert fnv1a("a") == 0xE40C292C          # vector de prueba oficial FNV-1a 32
    assert fnv1a("foobar") == 0xBF9CF968


def test_empty_and_missing():
    t = HashTable()
    assert len(t) == 0
    assert t.get("97000") is None
    assert not t.contains("97000")
    assert list(t.keys()) == []


def test_put_get_duplicates_same_key():
    t = HashTable()
    t.put("97000", 5)
    t.put("97000", 9)
    t.put("97000", 12)
    assert len(t) == 1                       # una sola clave
    assert list(t.get("97000")) == [5, 9, 12]


def test_forced_collisions_small_capacity():
    t = HashTable(capacity=1)
    t.MAX_LOAD = 1000.0                      # sin resize: todo en una cadena
    for k in ("a", "b", "c", "d"):
        t.put(k, ord(k))
    assert t.collisions == 3
    assert t.stats()["longest_chain"] == 4
    for k in ("a", "b", "c", "d"):
        assert list(t.get(k)) == [ord(k)]


def test_resize_keeps_everything_and_load_factor():
    t = HashTable()
    for i in range(5000):
        t.put(f"{i:05d}", i)
    assert t.resizes > 0
    assert len(t) == 5000
    assert t.load_factor <= HashTable.MAX_LOAD
    for i in range(0, 5000, 7):
        assert list(t.get(f"{i:05d}")) == [i]
    assert sorted(t.keys()) == [f"{i:05d}" for i in range(5000)]


def test_bad_capacity():
    with pytest.raises(ValueError):
        HashTable(0)


REAL = os.path.join("Data", "CPdescarga.xls")


@pytest.mark.skipif(not os.path.exists(REAL), reason="dataset real no está en Data/")
def test_real_dataset_matches_brute_force():
    from src.loader import load_dataset
    data, _ = load_dataset(REAL)
    idx = build_cp_index(data)
    for cp in ("97000", "85203", "01000", "99998"):
        brute = [i for i in range(len(data)) if data[i].cp == cp]
        found = idx.get(cp)
        assert (list(found) if found else []) == brute
    assert idx.get("00000") is None
