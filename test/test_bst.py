import os
import random
import pytest
from src.indexes import BST, build_cp_range_index


def vals(arr):
    return list(arr)


def test_empty():
    t = BST()
    assert len(t) == 0 and t.height() == 0
    assert t.get(5) is None
    assert vals(t.range(0, 99999)) == []
    assert t.min_key() is None and t.max_key() is None


def test_single_and_duplicates():
    t = BST()
    t.insert(97000, 1)
    t.insert(97000, 7)
    t.insert(97000, 9)
    assert len(t) == 1                      # una sola clave
    assert vals(t.get(97000)) == [1, 7, 9]
    assert vals(t.range(97000, 97000)) == [1, 7, 9]


def test_range_inclusive_bounds_and_order():
    t = BST()
    for k in (50, 30, 70, 20, 40, 60, 80):
        t.insert(k, k * 10)
    assert vals(t.range(30, 70)) == [300, 400, 500, 600, 700]
    assert vals(t.range(31, 69)) == [400, 500, 600]
    assert vals(t.range(0, 19)) == []
    assert vals(t.range(81, 99)) == []
    assert vals(t.range(0, 999)) == [200, 300, 400, 500, 600, 700, 800]
    assert vals(t.range(70, 30)) == []      # lo > hi
    assert t.min_key() == 20 and t.max_key() == 80


def test_matches_brute_force_random():
    rnd = random.Random(1)
    keys = [rnd.randint(0, 2000) for _ in range(3000)]   # con muchos duplicados
    t = BST()
    for i, k in enumerate(keys):
        t.insert(k, i)
    for _ in range(50):
        lo = rnd.randint(0, 2000)
        hi = lo + rnd.randint(0, 300)
        brute = sorted((k, i) for i, k in enumerate(keys) if lo <= k <= hi)
        assert vals(t.range(lo, hi)) == [i for _, i in brute]


def test_sorted_input_degenerates_but_works():
    t = BST()
    n = 5000                                # > límite de recursión de Python
    for k in range(n):
        t.insert(k, k)
    assert t.height() == n                  # degenerado: altura = n
    assert vals(t.range(10, 14)) == [10, 11, 12, 13, 14]


REAL = os.path.join("Data", "CPdescarga.xls")


@pytest.mark.skipif(not os.path.exists(REAL), reason="dataset real no está en Data/")
def test_real_range_matches_brute_force():
    from src.loader import load_dataset
    data, _ = load_dataset(REAL)
    # subconjunto (la entrada del archivo está casi ordenada: el BST queda muy alto)
    n = 20000
    sub = [data[i] for i in range(n)]
    t = build_cp_range_index(sub)
    for lo, hi in ((20000, 20299), (1000, 1999), (0, 99999)):
        brute = sorted((r.cp_int, i) for i, r in enumerate(sub) if lo <= r.cp_int <= hi)
        assert vals(t.range(lo, hi)) == [i for _, i in brute]
