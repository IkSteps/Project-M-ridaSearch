"""Motor principal: integra carga, índices, ordenamientos, grafo e historial.

    eng = Engine.from_file("Data/CPdescarga.xls")
    eng.run(Query("cp", "97000"))         # búsqueda exacta  (HashTable)
    eng.run(Query("range", 97000, 97100)) # rango de CP       (AVL)
    eng.run(Query("prefix", "san an"))    # autocompletado    (Trie)
    eng.run(Query("fuzzy", "sn angel"))   # búsqueda difusa   (Trie + Levenshtein, booster)
    eng.run(Query("hops", "97000", 2))    # vecinos a N saltos (BFS)
    eng.run(Query("route", "97000", "97300"))  # ruta más corta (Dijkstra)
    eng.run(Query("top", 10))             # municipios con más colonias (Top-K Min-Heap)
    eng.undo(); eng.redo()                # historial (pilas)
    eng.enqueue(Query(...)); eng.run_batch()  # lote (cola)

Los índices y el grafo se construyen la primera vez que se usan (carga rápida) y
se miden para el reporte en `eng.build_times`.
"""
import time

from .graph import build_graph
from .history import BatchQueue, History, Query
from .indexes import AVL, BST, build_colonia_trie, build_cp_index, build_cp_range_index
from .loader import clean_cp, load_dataset
from .models import normalize_text
from .sorting import merge_sort, sort_by_location, top_k_groups
from .storage import DynamicArray, FixedArray

MAX_LIMIT = 1000


class QueryError(ValueError):
    """Consulta mal formada (mensaje claro para el usuario)."""


def _to_int(value, name, lo=None, hi=None):
    try:
        n = int(str(value).strip())
    except (TypeError, ValueError):
        raise QueryError(f"{name} debe ser un número entero (recibido: {value!r})") from None
    if (lo is not None and n < lo) or (hi is not None and n > hi):
        raise QueryError(f"{name} fuera de rango [{lo}, {hi}] (recibido: {n})")
    return n


def _limit(value, default=10):
    return default if value is None else _to_int(value, "límite", 1, MAX_LIMIT)


class Engine:
    def __init__(self, records, report=None, tree="avl"):
        self.records = records
        self.report = report
        self.tree_kind = tree
        self.build_times = {}
        self._cp_index = None
        self._range_index = None
        self._trie = None
        self._graph = None
        self.history = History()
        self.batch = BatchQueue()

    @classmethod
    def from_file(cls, path, duplicates="keep", tree="avl"):
        t = time.perf_counter()
        records, report = load_dataset(path, duplicates)
        eng = cls(records, report, tree)
        eng.build_times["carga"] = time.perf_counter() - t
        return eng

    # ------------------------------------------------------------ índices perezosos
    def _timed(self, name, fn):
        t = time.perf_counter()
        out = fn()
        self.build_times[name] = time.perf_counter() - t
        return out

    @property
    def cp_index(self):
        if self._cp_index is None:
            self._cp_index = self._timed("hash", lambda: build_cp_index(self.records))
        return self._cp_index

    @property
    def range_index(self):
        if self._range_index is None:
            cls = BST if self.tree_kind == "bst" else AVL
            self._range_index = self._timed(self.tree_kind, lambda: build_cp_range_index(self.records, cls()))
        return self._range_index

    @property
    def trie(self):
        if self._trie is None:
            self._trie = self._timed("trie", lambda: build_colonia_trie(self.records))
        return self._trie

    @property
    def graph(self):
        if self._graph is None:
            self._graph = self._timed("grafo", lambda: build_graph(self.records))
        return self._graph

    def _pick(self, indices):
        out = DynamicArray()
        if indices is not None:
            for i in range(len(indices)):
                out.append(self.records[indices[i]])
        return out

    # ------------------------------------------------------------ consultas
    def search_cp(self, cp):
        code = clean_cp(cp)
        if code is None:
            raise QueryError(f"CP inválido: {cp!r} (debe ser de 5 dígitos entre 01000 y 99999)")
        return self._pick(self.cp_index.get(code))

    def search_range(self, lo, hi):
        lo = _to_int(lo, "CP inicial", 0, 99999)
        hi = _to_int(hi, "CP final", 0, 99999)
        if lo > hi:
            raise QueryError(f"rango invertido: {lo} > {hi}")
        return self._pick(self.range_index.range(lo, hi))

    def autocomplete(self, prefix, limit=10):
        return self.trie.autocomplete(normalize_text(str(prefix)), _limit(limit))

    def fuzzy(self, text, max_dist=1, limit=10):
        d = _to_int(max_dist, "distancia", 0, 3)
        return self.trie.fuzzy(normalize_text(str(text)), d, _limit(limit))

    def records_of(self, match):
        """Registros de un TrieMatch."""
        return self._pick(match.values)

    def hops(self, cp, n):
        code = clean_cp(cp)
        if code is None:
            raise QueryError(f"CP inválido: {cp!r}")
        n = _to_int(n, "saltos", 0, 50)
        if self.graph.find(code) < 0:
            raise QueryError(f"el CP {code} no está en el grafo")
        return self.graph.bfs_n_hops(code, n)

    def route(self, cp_a, cp_b):
        a, b = clean_cp(cp_a), clean_cp(cp_b)
        if a is None or b is None:
            raise QueryError(f"CP inválido: {cp_a!r} / {cp_b!r}")
        for c in (a, b):
            if self.graph.find(c) < 0:
                raise QueryError(f"el CP {c} no está en el grafo")
        return self.graph.shortest_path(a, b)

    def top_municipios(self, k=10):
        k = _to_int(k, "k", 1, MAX_LIMIT)
        return top_k_groups(self.records, k, lambda r: r.estado + " | " + r.municipio)

    def sorted_by_location(self):
        """Copia ordenada por estado, municipio, colonia y CP (Merge Sort multi-llave)."""
        n = len(self.records)
        copy = FixedArray(n)
        for i in range(n):
            copy[i] = self.records[i]
        return sort_by_location(copy, merge_sort)

    # ------------------------------------------------------------ historial y lote
    def execute(self, q):
        """Ejecuta una consulta SIN tocar el historial."""
        k, a = q.kind, q.args
        if k == "cp":
            return self.search_cp(a[0])
        if k == "range":
            return self.search_range(a[0], a[1])
        if k == "prefix":
            return self.autocomplete(a[0], a[1] if len(a) > 1 else 10)
        if k == "fuzzy":
            return self.fuzzy(a[0], a[1] if len(a) > 1 else 1, a[2] if len(a) > 2 else 10)
        if k == "hops":
            return self.hops(a[0], a[1])
        if k == "route":
            return self.route(a[0], a[1])
        if k == "top":
            return self.top_municipios(a[0] if a else 10)
        raise QueryError(f"consulta desconocida: {k!r}")

    def run(self, q):
        """Ejecuta y registra en el historial (solo si la consulta es válida)."""
        result = self.execute(q)
        self.history.record(q)
        return result

    def undo(self):
        q = self.history.undo()
        return None if q is None else (q, self.execute(q))

    def redo(self):
        q = self.history.redo()
        return None if q is None else (q, self.execute(q))

    def enqueue(self, q):
        self.batch.add(q)

    def run_batch(self):
        return self.batch.run_all(self.run)

    # ------------------------------------------------------------ presentación
    def format(self, q, result, max_items=10):
        lines = DynamicArray()
        k = q.kind
        if result is None:
            return "  (sin resultado: no hay ruta entre esos CP)"
        if k in ("cp", "range"):
            lines.append(f"  {len(result)} registro(s)")
            for i in range(min(len(result), max_items)):
                r = result[i]
                lines.append(f"  {r.cp}  {r.colonia} ({r.tipo}) - {r.municipio}, {r.estado}")
        elif k in ("prefix", "fuzzy"):
            lines.append(f"  {len(result)} coincidencia(s)")
            for i in range(min(len(result), max_items)):
                m = result[i]
                extra = f"  [dist={m.distance}]" if k == "fuzzy" else ""
                first = self.records[m.values[0]]
                lines.append(f"  {m.word}  -> {len(m.values)} CP(s), ej. {first.cp} {first.municipio}, {first.estado}{extra}")
        elif k == "hops":
            lines.append(f"  {len(result)} CP alcanzable(s)")
            for i in range(min(len(result), max_items)):
                cp, h = result[i]
                lines.append(f"  {cp}  a {h} salto(s)")
        elif k == "route":
            lines.append(f"  distancia total: {result.distance:.2f}  ({len(result.path)} CP)")
            names = DynamicArray()
            for i in range(len(result.path)):
                names.append(self.graph.describe(result.path[i]))
            show = min(len(names), max_items)
            for i in range(show):
                lines.append(f"  {i + 1}. {names[i]}")
            if len(names) > show:
                lines.append(f"  ... y {len(names) - show} más hasta {names[len(names) - 1]}")
        elif k == "top":
            for i in range(min(len(result), max_items)):
                lines.append(f"  {i + 1}. {result[i].key}: {result[i].count} colonias")
        out = ""
        for i in range(len(lines)):
            out += lines[i] + ("\n" if i < len(lines) - 1 else "")
        return out

    def stats(self):
        n = len(self.records)
        info = f"{n} registros"
        if self._cp_index is not None:
            s = self._cp_index.stats()
            info += f" | hash: {s['keys']} CP, colisiones={s['collisions']}, cadena máx={s['longest_chain']}"
        if self._range_index is not None:
            info += f" | {self.tree_kind}: altura {self._range_index.height()}"
        if self._trie is not None:
            info += f" | trie: {self._trie.nodes} nodos"
        if self._graph is not None:
            info += f" | grafo: {self._graph.n_nodes} nodos, {self._graph.n_edges} aristas"
        return info
