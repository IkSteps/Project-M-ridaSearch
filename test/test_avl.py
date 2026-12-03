import math
import os
import random
import pytest
from src.indexes import AVL, BST, build_cp_range_index


def vals(a):
    return list(a)


def test_empty():
    t = AVL()
    assert len(t) == 0 and t.height() == 0 and t.is_valid()
    assert t.get(1) is None and vals(t.range(0, 10)) == []


@pytest.mark.parametrize("order,case", [
    ((3, 2, 1), "LL"), ((1, 2, 3), "RR"), ((3, 1, 2), "LR"), ((1, 3, 2), "RL")])
def test_four_rotation_cases(order, case):
    t = AVL()
    for k in order:
        t.insert(k, k)
    assert t.rotations[case] == 1 and t.total_rotations() == 1
    assert t.height() == 2 and t.is_valid()
    assert t._root.key == 2                   # en los 4 casos la raíz queda en 2
    assert vals(t.range(1, 3)) == [1, 2, 3]


def test_duplicates():
    t = AVL()
    for v in (4, 8, 15):
        t.insert(97000, v)
    assert len(t) == 1 and vals(t.get(97000)) == [4, 8, 15]
    assert t.is_valid()


def test_sorted_input_stays_balanced():
    n = 10000
    t = AVL()
    for k in range(n):
        t.insert(k, k)
    assert t.is_valid()
    assert t.height() <= 1.44 * math.log2(n + 2)     # cota teórica AVL
    assert t.height() < 20                           # el BST daría 10,000
    assert vals(t.range(100, 104)) == [100, 101, 102, 103, 104]


def test_reverse_input_stays_balanced():
    t = AVL()
    for k in range(5000, 0, -1):
        t.insert(k, k)
    assert t.is_valid() and t.height() < 20


def test_random_matches_bst_and_brute_force():
    rnd = random.Random(3)
    keys = [rnd.randint(0, 3000) for _ in range(4000)]
    a, b = AVL(), BST()
    for i, k in enumerate(keys):
        a.insert(k, i)
        b.insert(k, i)
    assert a.is_valid() and len(a) == len(b)
    for _ in range(50):
        lo = rnd.randint(0, 3000)
        hi = lo + rnd.randint(0, 400)
        brute = [i for _, i in sorted((k, i) for i, k in enumerate(keys) if lo <= k <= hi)]
        assert vals(a.range(lo, hi)) == brute == vals(b.range(lo, hi))


REAL = os.path.join("Data", "CPdescarga.xls")


@pytest.mark.skipif(not os.path.exists(REAL), reason="dataset real no está en Data/")
def test_real_dataset_full():
    from src.loader import load_dataset
    data, _ = load_dataset(REAL)
    t = build_cp_range_index(data, AVL())            # dataset completo, orden del archivo
    assert t.is_valid()
    assert t.height() <= 1.44 * math.log2(len(t) + 2)
    lo, hi = 97000, 97299
    brute = sorted((r.cp_int, i) for i, r in enumerate(data) if lo <= r.cp_int <= hi)
    assert vals(t.range(lo, hi)) == [i for _, i in brute]
