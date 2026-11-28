"""Índices del motor (Módulo A).

HashTable: búsqueda exacta por código postal.
  * Resolución de colisiones: ENCADENAMIENTO SEPARADO con nodos propios.
    Justificación: un CP tiene muchas colonias, así que cada clave guarda una
    lista de índices; el encadenamiento tolera factores de carga altos sin
    degradarse como el open addressing (que sufre clustering y necesita
    tombstones al borrar).
  * Función hash: FNV-1a de 32 bits implementada a mano.
  * Redimensionado: se duplica la capacidad cuando carga > 0.7.
Solo se usa una lista de tamaño fijo como "arreglo crudo" de buckets.
"""
from .storage import DynamicArray

_FNV_OFFSET = 2166136261
_FNV_PRIME = 16777619


def fnv1a(key):
    """FNV-1a 32 bits sobre los caracteres de la clave. O(len(key))."""
    h = _FNV_OFFSET
    for ch in key:
        h ^= ord(ch)
        h = (h * _FNV_PRIME) & 0xFFFFFFFF
    return h


class _Node:
    __slots__ = ("key", "values", "next")

    def __init__(self, key, next_node):
        self.key = key
        self.values = DynamicArray(2)   # índices de registros con esta clave
        self.next = next_node


class HashTable:
    MAX_LOAD = 0.7

    def __init__(self, capacity=16):
        if capacity < 1:
            raise ValueError("capacity debe ser >= 1")
        self._capacity = capacity
        self._buckets = [None] * capacity
        self._keys = 0            # claves distintas
        self.collisions = 0       # claves nuevas que cayeron en bucket ocupado
        self.resizes = 0

    # --- API pública -------------------------------------------------
    def __len__(self):
        return self._keys

    def put(self, key, value):
        """Asocia value a key (varios valores por clave). O(1) amortizado."""
        node = self._find(key)
        if node is None:
            if (self._keys + 1) / self._capacity > self.MAX_LOAD:
                self._resize()
            i = fnv1a(key) % self._capacity
            head = self._buckets[i]
            if head is not None:
                self.collisions += 1
            node = _Node(key, head)
            self._buckets[i] = node
            self._keys += 1
        node.values.append(value)

    def get(self, key):
        """DynamicArray de valores o None si no existe. O(1) esperado."""
        node = self._find(key)
        return None if node is None else node.values

    def contains(self, key):
        return self._find(key) is not None

    def keys(self):
        for head in self._buckets:
            node = head
            while node is not None:
                yield node.key
                node = node.next

    @property
    def capacity(self):
        return self._capacity

    @property
    def load_factor(self):
        return self._keys / self._capacity

    def stats(self):
        """Métricas para el reporte: ocupación y largo de cadenas."""
        used = longest = total = 0
        for head in self._buckets:
            n = 0
            node = head
            while node is not None:
                n += 1
                node = node.next
            if n:
                used += 1
                total += n
                if n > longest:
                    longest = n
        return {
            "keys": self._keys,
            "capacity": self._capacity,
            "load_factor": round(self.load_factor, 3),
            "buckets_used": used,
            "collisions": self.collisions,
            "resizes": self.resizes,
            "longest_chain": longest,
            "avg_chain_used": round(total / used, 3) if used else 0.0,
        }

    # --- internos ----------------------------------------------------
    def _find(self, key):
        node = self._buckets[fnv1a(key) % self._capacity]
        while node is not None:
            if node.key == key:
                return node
            node = node.next
        return None

    def _resize(self):
        """Duplica capacidad y reubica los nodos existentes. O(n)."""
        old = self._buckets
        self._capacity *= 2
        self._buckets = [None] * self._capacity
        for head in old:
            node = head
            while node is not None:
                nxt = node.next
                i = fnv1a(node.key) % self._capacity
                node.next = self._buckets[i]
                self._buckets[i] = node
                node = nxt
        self.resizes += 1


def build_cp_index(records):
    """Construye el índice CP -> índices de registros en 'records'."""
    table = HashTable()
    for i in range(len(records)):
        table.put(records[i].cp, i)
    return table
