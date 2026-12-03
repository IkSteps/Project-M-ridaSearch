"""Estructuras lineales propias.

DynamicArray: arreglo con duplicación de capacidad (push O(1) amortizado).
El buffer es una lista de tamaño fijo que se reemplaza por otra del doble
de tamaño al llenarse; nunca se usa list.append.
"""


class DynamicArray:
    def __init__(self, capacity=8):
        if capacity < 1:
            raise ValueError("capacity debe ser >= 1")
        self._capacity = capacity
        self._size = 0
        self._data = [None] * capacity
        self.resizes = 0  # métrica para el reporte

    def __len__(self):
        return self._size

    def _check(self, i):
        if not -self._size <= i < self._size:
            raise IndexError("índice fuera de rango")
        return i + self._size if i < 0 else i

    def __getitem__(self, i):
        return self._data[self._check(i)]

    def __setitem__(self, i, value):
        self._data[self._check(i)] = value

    def __iter__(self):
        for i in range(self._size):
            yield self._data[i]

    def _grow(self):
        new_cap = self._capacity * 2
        new_data = [None] * new_cap
        for i in range(self._size):
            new_data[i] = self._data[i]
        self._data, self._capacity = new_data, new_cap
        self.resizes += 1

    def append(self, value):
        """O(1) amortizado."""
        if self._size == self._capacity:
            self._grow()
        self._data[self._size] = value
        self._size += 1

    def pop(self):
        if self._size == 0:
            raise IndexError("pop de arreglo vacío")
        self._size -= 1
        value = self._data[self._size]
        self._data[self._size] = None
        return value

    @property
    def capacity(self):
        return self._capacity


class FixedArray:
    """Arreglo de tamaño fijo (buffer crudo propio).

    Sustituye a [None] * n en ordenamientos, grafo y heaps: así ningún módulo
    construye sus estructuras con listas nativas. Soporta len, índice, asignación
    por índice e iteración.
    """
    __slots__ = ("_a", "_n")

    def __init__(self, n, fill=None):
        if n < 0:
            raise ValueError("n debe ser >= 0")
        self._n = n
        self._a = [fill] * n

    def __len__(self):
        return self._n

    def __getitem__(self, i):
        if i < 0:
            i += self._n
        if i < 0 or i >= self._n:
            raise IndexError("índice fuera de rango")
        return self._a[i]

    def __setitem__(self, i, value):
        if i < 0:
            i += self._n
        if i < 0 or i >= self._n:
            raise IndexError("índice fuera de rango")
        self._a[i] = value

    def __iter__(self):
        for i in range(self._n):
            yield self._a[i]
