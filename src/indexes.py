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
from .storage import DynamicArray, FixedArray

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


# ======================================================================
# BST: consultas por RANGO de código postal
# ======================================================================
class _BSTNode:
    __slots__ = ("key", "values", "left", "right")

    def __init__(self, key):
        self.key = key
        self.values = DynamicArray(2)   # índices de registros con este CP (duplicados)
        self.left = None
        self.right = None


class BST:
    """Árbol binario de búsqueda SIN balanceo, clave = CP como entero.

    Todo es iterativo (insertar, buscar, rango, altura): con entrada ordenada
    el árbol degenera en una lista de altura n y una versión recursiva
    reventaría el límite de recursión de Python.

    Complejidades (h = altura, k = resultados):
        insert / get : O(h)         (O(log n) promedio, O(n) con entrada ordenada)
        range        : O(h + k)     recorrido in-order podado
    """

    def __init__(self):
        self._root = None
        self._keys = 0

    def __len__(self):
        return self._keys

    def insert(self, key, value):
        """Inserta value bajo key; claves repetidas acumulan valores en el mismo nodo."""
        if self._root is None:
            self._root = _BSTNode(key)
            self._keys = 1
            self._root.values.append(value)
            return
        node = self._root
        while True:
            if key == node.key:
                node.values.append(value)
                return
            if key < node.key:
                if node.left is None:
                    node.left = _BSTNode(key)
                    node.left.values.append(value)
                    self._keys += 1
                    return
                node = node.left
            else:
                if node.right is None:
                    node.right = _BSTNode(key)
                    node.right.values.append(value)
                    self._keys += 1
                    return
                node = node.right

    def get(self, key):
        """DynamicArray de valores o None. O(h)."""
        node = self._root
        while node is not None:
            if key == node.key:
                return node.values
            node = node.left if key < node.key else node.right
        return None

    def range(self, lo, hi):
        """Valores con lo <= clave <= hi, en orden ascendente de clave. O(h + k).

        Poda: nunca se visita un subárbol que no puede contener claves del rango
        (si node.key < lo se salta su izquierda; si node.key > hi se detiene todo).
        """
        out = DynamicArray()
        if lo > hi:
            return out
        stack = DynamicArray()          # pila propia (no recursión)
        node = self._root
        while node is not None or len(stack) > 0:
            while node is not None:
                if node.key < lo:       # este nodo y su izquierda quedan fuera
                    node = node.right
                else:
                    stack.append(node)
                    node = node.left
            if len(stack) == 0:
                break
            node = stack.pop()
            if node.key > hi:           # todo lo que sigue es mayor: fin
                break
            for v in node.values:
                out.append(v)
            node = node.right
        return out

    def min_key(self):
        node = self._root
        if node is None:
            return None
        while node.left is not None:
            node = node.left
        return node.key

    def max_key(self):
        node = self._root
        if node is None:
            return None
        while node.right is not None:
            node = node.right
        return node.key

    def height(self):
        """Altura en nodos (árbol vacío = 0). Iterativo por niveles con pila propia. O(n)."""
        if self._root is None:
            return 0
        best = 0
        stack = DynamicArray()
        stack.append((self._root, 1))
        while len(stack) > 0:
            node, depth = stack.pop()
            if depth > best:
                best = depth
            if node.left is not None:
                stack.append((node.left, depth + 1))
            if node.right is not None:
                stack.append((node.right, depth + 1))
        return best


def build_cp_range_index(records, tree=None):
    """Construye el índice CP(int) -> índices de registros. Acepta un árbol vacío
    (BST o AVL) para poder comparar implementaciones con los mismos datos."""
    tree = BST() if tree is None else tree
    for i in range(len(records)):
        tree.insert(records[i].cp_int, i)
    return tree


# ======================================================================
# AVL: BST auto-balanceado (booster)
# ======================================================================
class _AVLNode(_BSTNode):
    __slots__ = ("h",)

    def __init__(self, key):
        super().__init__(key)
        self.h = 1          # altura del subárbol en nodos


def _h(node):
    return 0 if node is None else node.h


class AVL(BST):
    """Árbol AVL: |altura(izq) - altura(der)| <= 1 en todo nodo.

    Hereda get / range / min_key / max_key del BST (no dependen del balanceo).
    La inserción rebalancea con 4 casos de rotación:
        LL -> rotación simple a la derecha     RR -> rotación simple a la izquierda
        LR -> izquierda sobre hijo + derecha   RL -> derecha sobre hijo + izquierda
    Garantiza altura <= 1.44 * log2(n + 2), sin importar el orden de entrada,
    así que insert / get son O(log n) y range es O(log n + k).
    La recursión es segura: la profundidad es O(log n) (~40 niveles con 160k claves).
    """

    def __init__(self):
        super().__init__()
        self.rotations = {"LL": 0, "RR": 0, "LR": 0, "RL": 0}

    def insert(self, key, value):
        self._root = self._insert(self._root, key, value)

    def height(self):
        """O(1): la altura vive en la raíz."""
        return _h(self._root)

    def total_rotations(self):
        return (self.rotations["LL"] + self.rotations["RR"]
                + self.rotations["LR"] + self.rotations["RL"])

    # --- internos ----------------------------------------------------
    def _insert(self, node, key, value):
        if node is None:
            self._keys += 1
            new = _AVLNode(key)
            new.values.append(value)
            return new
        if key == node.key:
            node.values.append(value)       # clave repetida: no cambia la forma
            return node
        if key < node.key:
            node.left = self._insert(node.left, key, value)
        else:
            node.right = self._insert(node.right, key, value)
        return self._rebalance(node)

    def _rebalance(self, node):
        node.h = 1 + max(_h(node.left), _h(node.right))
        balance = _h(node.left) - _h(node.right)
        if balance > 1:                                   # pesado a la izquierda
            if _h(node.left.left) < _h(node.left.right):  # caso LR
                node.left = self._rot_left(node.left)
                self.rotations["LR"] += 1
            else:
                self.rotations["LL"] += 1
            return self._rot_right(node)
        if balance < -1:                                  # pesado a la derecha
            if _h(node.right.right) < _h(node.right.left):  # caso RL
                node.right = self._rot_right(node.right)
                self.rotations["RL"] += 1
            else:
                self.rotations["RR"] += 1
            return self._rot_left(node)
        return node

    @staticmethod
    def _rot_right(y):
        x = y.left
        y.left = x.right
        x.right = y
        y.h = 1 + max(_h(y.left), _h(y.right))
        x.h = 1 + max(_h(x.left), _h(x.right))
        return x

    @staticmethod
    def _rot_left(x):
        y = x.right
        x.right = y.left
        y.left = x
        x.h = 1 + max(_h(x.left), _h(x.right))
        y.h = 1 + max(_h(y.left), _h(y.right))
        return y

    def is_valid(self):
        """Verifica orden BST, alturas correctas y balance en todo nodo (para tests)."""
        def check(node, lo, hi):
            if node is None:
                return 0
            if (lo is not None and node.key <= lo) or (hi is not None and node.key >= hi):
                raise AssertionError("orden BST violado")
            hl = check(node.left, lo, node.key)
            hr = check(node.right, node.key, hi)
            if abs(hl - hr) > 1:
                raise AssertionError("desbalanceado")
            if node.h != 1 + max(hl, hr):
                raise AssertionError("altura almacenada incorrecta")
            return 1 + max(hl, hr)
        check(self._root, None, None)
        return True
<<<<<<< HEAD
=======


# ======================================================================
# Trie: autocompletado de colonia (+ búsqueda difusa como booster)
# ======================================================================
class _TrieNode:
    """Hijos como lista enlazada ordenada por carácter (primer hijo / siguiente hermano).
    Sin dict: el recorrido sale en orden alfabético sin ordenar nada."""
    __slots__ = ("ch", "child", "sibling", "values")

    def __init__(self, ch):
        self.ch = ch
        self.child = None
        self.sibling = None
        self.values = None      # DynamicArray de índices de registros (solo nodos terminales)


class TrieMatch:
    __slots__ = ("word", "values", "distance")

    def __init__(self, word, values, distance=0):
        self.word = word
        self.values = values
        self.distance = distance

    def __repr__(self):
        return f"TrieMatch({self.word!r}, n={len(self.values)}, dist={self.distance})"


class Trie:
    """Árbol de prefijos sobre colonia normalizada (minúsculas, sin acentos).

    insert O(L * a) con a = tamaño del alfabeto (~40), autocomplete O(L + salida).
    Todo es iterativo: nombres larguísimos o corruptos no revientan la recursión.
    """
    MAX_WORD = 200          # nombres más largos se truncan (defensa ante datos corruptos)

    def __init__(self):
        self._root = _TrieNode("")
        self.nodes = 1
        self.words = 0

    def __len__(self):
        return self.words

    def insert(self, word, value):
        if not word:
            return
        if len(word) > self.MAX_WORD:
            word = word[:self.MAX_WORD]
        node = self._root
        for ch in word:
            prev = None
            cur = node.child
            while cur is not None and cur.ch < ch:
                prev = cur
                cur = cur.sibling
            if cur is None or cur.ch != ch:
                new = _TrieNode(ch)
                new.sibling = cur
                if prev is None:
                    node.child = new
                else:
                    prev.sibling = new
                self.nodes += 1
                cur = new
            node = cur
        if node.values is None:
            node.values = DynamicArray(2)
            self.words += 1
        node.values.append(value)

    def _walk(self, text):
        node = self._root
        for ch in text:
            cur = node.child
            while cur is not None and cur.ch < ch:
                cur = cur.sibling
            if cur is None or cur.ch != ch:
                return None
            node = cur
        return node

    def get(self, word):
        """Índices de registros cuya colonia normalizada es exactamente word, o None."""
        node = self._walk(word[:self.MAX_WORD])
        return None if node is None else node.values

    def autocomplete(self, prefix, limit=10):
        """Hasta `limit` colonias que empiezan con prefix, en orden alfabético."""
        out = DynamicArray()
        if limit <= 0:
            return out
        node = self._walk(prefix[:self.MAX_WORD])
        if node is None:
            return out
        stack = DynamicArray()
        stack.append((node, prefix[:self.MAX_WORD]))
        while len(stack) > 0 and len(out) < limit:
            node, word = stack.pop()
            if node.values is not None:
                out.append(TrieMatch(word, node.values))
            kids = DynamicArray()
            cur = node.child
            while cur is not None:
                kids.append(cur)
                cur = cur.sibling
            for i in range(len(kids) - 1, -1, -1):
                stack.append((kids[i], word + kids[i].ch))
        return out

    def fuzzy(self, query, max_dist=1, limit=10):
        """Colonias a distancia de edición (Levenshtein) <= max_dist de query.

        Recorre el trie llevando una fila de la tabla de edición por nodo y poda
        las ramas cuya mejor distancia ya excede max_dist. Resultado ordenado por
        (distancia, palabra).
        """
        from .sorting import merge_sort
        found = DynamicArray()
        query = query[:self.MAX_WORD]
        if limit <= 0 or max_dist < 0:
            return found
        n = len(query)
        first = FixedArray(n + 1)
        for j in range(n + 1):
            first[j] = j
        stack = DynamicArray()
        kid = self._root.child
        while kid is not None:
            stack.append((kid, kid.ch, first))
            kid = kid.sibling
        while len(stack) > 0:
            node, word, prev = stack.pop()
            row = FixedArray(n + 1)
            row[0] = prev[0] + 1
            best = row[0]
            for j in range(1, n + 1):
                cost = 0 if query[j - 1] == node.ch else 1
                v = prev[j - 1] + cost
                a = prev[j] + 1
                if a < v:
                    v = a
                b = row[j - 1] + 1
                if b < v:
                    v = b
                row[j] = v
                if v < best:
                    best = v
            if node.values is not None and row[n] <= max_dist:
                found.append(TrieMatch(word, node.values, row[n]))
            if best <= max_dist:
                kid = node.child
                while kid is not None:
                    stack.append((kid, word + kid.ch, row))
                    kid = kid.sibling
        merge_sort(found, less=lambda a, b: (a.distance, a.word) < (b.distance, b.word))
        if len(found) > limit:
            trimmed = DynamicArray()
            for i in range(limit):
                trimmed.append(found[i])
            return trimmed
        return found


def build_colonia_trie(records):
    """Construye el Trie colonia_norm -> índices de registros."""
    trie = Trie()
    for i in range(len(records)):
        trie.insert(records[i].colonia_norm, i)
    return trie
>>>>>>> f9a3e23162178dcc2008caf189d260bd1ad4a1bf
