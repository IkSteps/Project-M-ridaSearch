from .models import normalize_text
from .storage import DynamicArray, FixedArray


def _new_buffer(n):
    # Unico punto donde se crea almacenamiento (arreglo propio de tamano fijo).
    return FixedArray(n)


def make_less(key=None, reverse=False):
    if key is None:
        if reverse:
            return lambda a, b: b < a
        return lambda a, b: a < b
    if reverse:
        return lambda a, b: key(b) < key(a)
    return lambda a, b: key(a) < key(b)


def multi_key_less(specs):
    # specs: lista de (funcion_llave, descendente). Ej: [(f_estado, False), (f_mun, False), (f_col, False)]
    def less(a, b):
        for getter, desc in specs:
            ka = getter(a)
            kb = getter(b)
            if ka == kb:
                continue
            if desc:
                return kb < ka
            return ka < kb
        return False
    return less


def _resolve(key, reverse, less):
    if less is not None:
        return less
    return make_less(key, reverse)


# ---------------------------------------------------------------- cuadratico
def insertion_sort(data, key=None, reverse=False, less=None):
    less = _resolve(key, reverse, less)
    n = len(data)
    for i in range(1, n):
        current = data[i]
        j = i - 1
        while j >= 0 and less(current, data[j]):
            data[j + 1] = data[j]
            j -= 1
        data[j + 1] = current
    return data


# ------------------------------------------------------- divide y venceras
def merge_sort(data, key=None, reverse=False, less=None):
    less = _resolve(key, reverse, less)
    n = len(data)
    aux = _new_buffer(n)

    def merge(lo, mid, hi):
        for k in range(lo, hi):
            aux[k] = data[k]
        i = lo
        j = mid
        for k in range(lo, hi):
            if j >= hi or (i < mid and not less(aux[j], aux[i])):
                data[k] = aux[i]
                i += 1
            else:
                data[k] = aux[j]
                j += 1

    def rec(lo, hi):
        if hi - lo < 2:
            return
        mid = (lo + hi) // 2
        rec(lo, mid)
        rec(mid, hi)
        merge(lo, mid, hi)

    rec(0, n)
    return data


# ------------------------------------------------------------------ heap sort
def _sift_down(data, i, n, less):
    item = data[i]
    while True:
        child = 2 * i + 1
        if child >= n:
            break
        if child + 1 < n and less(data[child], data[child + 1]):
            child += 1
        if less(item, data[child]):
            data[i] = data[child]
            i = child
        else:
            break
    data[i] = item


def heap_sort(data, key=None, reverse=False, less=None):
    less = _resolve(key, reverse, less)
    n = len(data)
    for i in range(n // 2 - 1, -1, -1):
        _sift_down(data, i, n, less)
    for end in range(n - 1, 0, -1):
        data[0], data[end] = data[end], data[0]
        _sift_down(data, 0, end, less)
    return data


# --------------------------------------------------------- multi-llave
def multi_key_sort(data, specs, algorithm=merge_sort):
    return algorithm(data, less=multi_key_less(specs))


class _Keyed:
    __slots__ = ("rec", "estado", "municipio", "colonia", "cp")

    def __init__(self, rec):
        self.rec = rec
        self.estado = normalize_text(rec.estado)
        self.municipio = normalize_text(rec.municipio)
        self.colonia = rec.colonia_norm
        self.cp = rec.cp


def sort_by_location(data, algorithm=merge_sort):
    # Estado -> Municipio -> Colonia (sin acentos ni mayusculas) -> CP.
    # Las llaves normalizadas se calculan una sola vez por registro (no en cada comparacion).
    n = len(data)
    wrapped = _new_buffer(n)
    for i in range(n):
        wrapped[i] = _Keyed(data[i])
    specs = [
        (lambda w: w.estado, False),
        (lambda w: w.municipio, False),
        (lambda w: w.colonia, False),
        (lambda w: w.cp, False),
    ]
    algorithm(wrapped, less=multi_key_less(specs))
    for i in range(n):
        data[i] = wrapped[i].rec
    return data


# ------------------------------------------------------------- Min-Heap / Top-K
class MinHeap:
    def __init__(self, capacity, less=None):
        self._less = less if less is not None else (lambda a, b: a < b)
        self._a = _new_buffer(capacity)
        self._size = 0
        self._capacity = capacity

    def __len__(self):
        return self._size

    def peek(self):
        return self._a[0] if self._size > 0 else None

    def push(self, item):
        if self._size >= self._capacity:
            raise OverflowError("heap lleno")
        i = self._size
        self._size += 1
        a = self._a
        while i > 0:
            parent = (i - 1) // 2
            if self._less(item, a[parent]):
                a[i] = a[parent]
                i = parent
            else:
                break
        a[i] = item

    def _sift_down_root(self):
        a = self._a
        n = self._size
        i = 0
        item = a[0]
        while True:
            child = 2 * i + 1
            if child >= n:
                break
            if child + 1 < n and self._less(a[child + 1], a[child]):
                child += 1
            if self._less(a[child], item):
                a[i] = a[child]
                i = child
            else:
                break
        a[i] = item

    def replace_min(self, item):
        self._a[0] = item
        self._sift_down_root()

    def pop(self):
        if self._size == 0:
            raise IndexError("heap vacio")
        top = self._a[0]
        self._size -= 1
        if self._size > 0:
            self._a[0] = self._a[self._size]
            self._sift_down_root()
        return top


def top_k(data, k, key=None):
    # Los k mayores segun key, de mayor a menor. O(n log k) con Min-Heap de tamano k.
    if k <= 0:
        return _new_buffer(0)
    less = make_less(key)
    heap = MinHeap(k, less)
    for item in data:
        if len(heap) < k:
            heap.push(item)
        elif less(heap.peek(), item):
            heap.replace_min(item)
    size = len(heap)
    out = _new_buffer(size)
    for i in range(size - 1, -1, -1):
        out[i] = heap.pop()
    return out


class Group:
    __slots__ = ("key", "count")

    def __init__(self, key, count):
        self.key = key
        self.count = count

    def __repr__(self):
        return "Group(%r, %d)" % (self.key, self.count)


def count_by(data, key):
    # Agrupa contando (sin hash): ordena una copia y recorre las rachas.
    n = len(data)
    copy = _new_buffer(n)
    for i in range(n):
        copy[i] = data[i]
    merge_sort(copy, key=key)
    groups = DynamicArray()
    i = 0
    while i < n:
        j = i
        k = key(copy[i])
        while j < n and key(copy[j]) == k:
            j += 1
        groups.append(Group(k, j - i))
        i = j
    return groups


def top_k_groups(data, k, key):
    # Ej: top_k_groups(registros, 10, lambda r: r.municipio) -> municipios con mas colonias
    return top_k(count_by(data, key), k, key=lambda g: g.count)
