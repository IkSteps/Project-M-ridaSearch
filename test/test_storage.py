import pytest
from src.storage import DynamicArray


def test_empty():
    a = DynamicArray()
    assert len(a) == 0
    with pytest.raises(IndexError):
        a[0]
    with pytest.raises(IndexError):
        a.pop()


def test_append_and_grow():
    a = DynamicArray(2)
    for i in range(1000):
        a.append(i)
    assert len(a) == 1000
    assert a[0] == 0 and a[999] == 999 and a[-1] == 999
    assert a.capacity >= 1000
    assert a.resizes == 9  # 2 -> 1024


def test_iter_set_pop():
    a = DynamicArray()
    for i in range(5):
        a.append(i)
    a[2] = 99
    assert list(a) == [0, 1, 99, 3, 4]
    assert a.pop() == 4 and len(a) == 4


def test_bad_capacity():
    with pytest.raises(ValueError):
        DynamicArray(0)
