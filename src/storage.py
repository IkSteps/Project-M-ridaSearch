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
