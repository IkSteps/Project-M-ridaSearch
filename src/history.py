"""Módulo D: historial (Stack Undo/Redo) y lote de consultas (Queue Batch).

Stack  : pila sobre DynamicArray (push/pop O(1) amortizado).
Queue  : cola circular sobre arreglo propio que se duplica al llenarse (O(1)).
History: navegación tipo navegador sobre las consultas del usuario.
            * ejecutar una consulta nueva la apila en `undo` y vacía `redo`
            * undo()  -> regresa a la consulta anterior (la actual pasa a `redo`)
            * redo()  -> avanza otra vez
BatchQueue: consultas en espera que se ejecutan en orden FIFO con run_all().
"""
from .storage import DynamicArray, FixedArray


class Stack:
    def __init__(self):
        self._items = DynamicArray()

    def __len__(self):
        return len(self._items)

    def is_empty(self):
        return len(self._items) == 0

    def push(self, item):
        self._items.append(item)

    def pop(self):
        if len(self._items) == 0:
            raise IndexError("pop de pila vacía")
        return self._items.pop()

    def peek(self):
        if len(self._items) == 0:
            raise IndexError("peek de pila vacía")
        return self._items[len(self._items) - 1]

    def clear(self):
        self._items = DynamicArray()

    def __iter__(self):
        """De la base a la cima."""
        return iter(self._items)


class Queue:
    def __init__(self, capacity=8):
        if capacity < 1:
            raise ValueError("capacity debe ser >= 1")
        self._buf = FixedArray(capacity)
        self._capacity = capacity
        self._head = 0
        self._size = 0

    def __len__(self):
        return self._size

    def is_empty(self):
        return self._size == 0

    def _grow(self):
        new = FixedArray(self._capacity * 2)
        for i in range(self._size):
            new[i] = self._buf[(self._head + i) % self._capacity]
        self._buf = new
        self._capacity *= 2
        self._head = 0

    def enqueue(self, item):
        if self._size == self._capacity:
            self._grow()
        self._buf[(self._head + self._size) % self._capacity] = item
        self._size += 1

    def dequeue(self):
        if self._size == 0:
            raise IndexError("dequeue de cola vacía")
        item = self._buf[self._head]
        self._buf[self._head] = None
        self._head = (self._head + 1) % self._capacity
        self._size -= 1
        return item

    def peek(self):
        if self._size == 0:
            raise IndexError("peek de cola vacía")
        return self._buf[self._head]

    def __iter__(self):
        """Del frente al final, sin consumir."""
        for i in range(self._size):
            yield self._buf[(self._head + i) % self._capacity]


class Query:
    """Una consulta del usuario: kind en {'cp','range','prefix','fuzzy','route','hops'} + args."""
    __slots__ = ("kind", "args")

    def __init__(self, kind, *args):
        self.kind = kind
        self.args = args

    def __repr__(self):
        return f"Query({self.kind}, {', '.join(repr(a) for a in self.args)})"


class History:
    def __init__(self):
        self._undo = Stack()
        self._redo = Stack()
        self._current = None

    @property
    def current(self):
        return self._current

    def can_undo(self):
        return not self._undo.is_empty()

    def can_redo(self):
        return not self._redo.is_empty()

    def record(self, query):
        """Registra una consulta nueva (invalida el redo)."""
        if self._current is not None:
            self._undo.push(self._current)
        self._current = query
        self._redo.clear()

    def undo(self):
        """Devuelve la consulta anterior, o None si no hay."""
        if self._undo.is_empty():
            return None
        self._redo.push(self._current)
        self._current = self._undo.pop()
        return self._current

    def redo(self):
        if self._redo.is_empty():
            return None
        self._undo.push(self._current)
        self._current = self._redo.pop()
        return self._current

    def sizes(self):
        return len(self._undo), len(self._redo)


class BatchQueue:
    """Cola de consultas pendientes (FIFO) para ejecutar en lote."""

    def __init__(self):
        self._q = Queue()

    def __len__(self):
        return len(self._q)

    def add(self, query):
        self._q.enqueue(query)

    def pending(self):
        return iter(self._q)

    def run_all(self, runner):
        """Ejecuta cada consulta con runner(query) en orden. Un fallo individual no
        detiene el lote: se guarda el error y se continúa. Devuelve DynamicArray de
        (consulta, resultado, error)."""
        results = DynamicArray()
        while not self._q.is_empty():
            q = self._q.dequeue()
            try:
                results.append((q, runner(q), None))
            except Exception as exc:  # noqa: BLE001 - el lote nunca debe caerse
                results.append((q, None, f"{type(exc).__name__}: {exc}"))
        return results
