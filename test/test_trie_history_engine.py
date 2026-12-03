import pytest

from src.engine import Engine, QueryError
from src.history import BatchQueue, History, Queue, Query, Stack
from src.indexes import Trie
from src.models import PostalRecord
from src.storage import DynamicArray, FixedArray


def recs():
    data = [
        ("97000", "Centro", "Colonia", "Mérida", "Yucatán"),
        ("97010", "San Ángel", "Colonia", "Mérida", "Yucatán"),
        ("97020", "San Antonio", "Colonia", "Mérida", "Yucatán"),
        ("97100", "Santa Ana", "Colonia", "Mérida", "Yucatán"),
        ("97300", "Centro", "Colonia", "Kanasín", "Yucatán"),
        ("77000", "Chetumal Centro", "Colonia", "Othón P. Blanco", "Quintana Roo"),
    ]
    arr = DynamicArray()
    for cp, c, t, m, e in data:
        arr.append(PostalRecord(cp, c, t, m, e))
    return arr


# ---------------------------------------------------------------- storage
def test_fixed_array():
    a = FixedArray(3, 0)
    a[0], a[-1] = 5, 7
    assert list(a) == [5, 0, 7] and len(a) == 3
    with pytest.raises(IndexError):
        a[3]
    assert len(FixedArray(0)) == 0


# ---------------------------------------------------------------- trie
def test_trie_autocomplete_alphabetical():
    t = Trie()
    for i, w in enumerate(["san angel", "san antonio", "santa ana", "centro", "san angel"]):
        t.insert(w, i)
    out = t.autocomplete("san", 10)
    assert [m.word for m in out] == ["san angel", "san antonio", "santa ana"]
    assert list(out[0].values) == [0, 4]
    assert [m.word for m in t.autocomplete("san", 1)] == ["san angel"]
    assert len(t.autocomplete("zzz", 5)) == 0
    assert len(t.autocomplete("", 10)) == 4
    assert t.get("centro") is not None and t.get("cent") is None


def test_trie_fuzzy():
    t = Trie()
    for i, w in enumerate(["san angel", "san antonio", "centro"]):
        t.insert(w, i)
    assert [m.word for m in t.fuzzy("sn angel", 1)] == ["san angel"]
    assert [m.word for m in t.fuzzy("sam angel", 1)] == ["san angel"]
    assert t.fuzzy("sn angel", 0).__len__() == 0
    assert [m.distance for m in t.fuzzy("centr", 2)] == [1]


def test_trie_long_word_no_recursion_error():
    t = Trie()
    t.insert("a" * 5000, 0)
    assert len(t.autocomplete("a", 5)) == 1


# ---------------------------------------------------------------- stack / queue / history
def test_stack():
    s = Stack()
    for i in range(100):
        s.push(i)
    assert s.peek() == 99 and s.pop() == 99 and len(s) == 99
    s.clear()
    with pytest.raises(IndexError):
        s.pop()


def test_queue_wraparound_and_growth():
    q = Queue(2)
    out = []
    for i in range(50):
        q.enqueue(i)
        if i % 3 == 0:
            out.append(q.dequeue())
    while not q.is_empty():
        out.append(q.dequeue())
    assert out == list(range(50))
    with pytest.raises(IndexError):
        q.dequeue()


def test_history_undo_redo():
    h = History()
    a, b, c = Query("cp", "1"), Query("cp", "2"), Query("cp", "3")
    for q in (a, b, c):
        h.record(q)
    assert h.undo() is b and h.undo() is a and h.undo() is None
    assert h.redo() is b
    h.record(Query("cp", "9"))
    assert not h.can_redo() and h.redo() is None


def test_batch_continues_after_error():
    b = BatchQueue()
    for i in (1, 0, 2):
        b.add(Query("x", i))
    res = b.run_all(lambda q: 10 // q.args[0])
    assert [r[1] for r in res] == [10, None, 5] and "ZeroDivisionError" in res[1][2]


# ---------------------------------------------------------------- engine
@pytest.fixture
def eng():
    return Engine(recs())


def test_engine_queries(eng):
    assert len(eng.search_cp("97000")) == 1
    assert len(eng.search_cp(97000.0)) == 1
    assert len(eng.search_cp("11111")) == 0
    assert [r.cp for r in eng.search_range(97000, 97100)] == ["97000", "97010", "97020", "97100"]
    assert [m.word for m in eng.autocomplete("San A")] == ["san angel", "san antonio"]
    assert eng.fuzzy("sn angel")[0].word == "san angel"
    assert len(eng.hops("97000", 1)) >= 2
    assert eng.route("97000", "77000").distance > eng.route("97000", "97020").distance
    top = eng.top_municipios(2)
    assert top[0].key.endswith("Mérida") and top[0].count == 4
    assert [r.cp for r in eng.sorted_by_location()][0] == "77000"


@pytest.mark.parametrize("bad", [lambda e: e.search_cp("abc"), lambda e: e.search_range(5, 1),
                                 lambda e: e.search_range("a", 2), lambda e: e.hops("97000", -1),
                                 lambda e: e.hops("11111", 1), lambda e: e.route("97000", "11111"),
                                 lambda e: e.top_municipios(0), lambda e: e.autocomplete("x", 0),
                                 lambda e: e.execute(Query("nope"))])
def test_engine_errors_are_queryerror(eng, bad):
    with pytest.raises(QueryError):
        bad(eng)


def test_engine_history_and_batch(eng):
    eng.run(Query("cp", "97000"))
    eng.run(Query("range", 97000, 97010))
    q, res = eng.undo()
    assert q.kind == "cp" and len(res) == 1
    q, _ = eng.redo()
    assert q.kind == "range"
    with pytest.raises(QueryError):
        eng.run(Query("cp", "zz"))
    assert eng.history.current.kind == "range"          # la consulta inválida no ensucia el historial
    eng.enqueue(Query("cp", "97000"))
    eng.enqueue(Query("cp", "bad"))
    eng.enqueue(Query("prefix", "cen"))
    out = eng.run_batch()
    assert len(out) == 3 and out[1][2] is not None and out[0][2] is None and out[2][2] is None


def test_engine_format_all_kinds(eng):
    for q in (Query("cp", "97000"), Query("range", 97000, 97100), Query("prefix", "san"), Query("fuzzy", "sn angel"),
              Query("hops", "97000", 1), Query("route", "97000", "97100"), Query("top", 2)):
        text = eng.format(q, eng.execute(q))
        assert text.strip()
    assert "sin resultado" in eng.format(Query("route", "1", "2"), None)
