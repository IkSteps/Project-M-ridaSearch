from .sorting import merge_sort, MinHeap, _new_buffer
from .storage import DynamicArray

# Modelo del grafo (justificacion para el reporte)
# - Nodo: un codigo postal unico.
# - Arista: cada CP se conecta con sus K vecinos siguientes en el orden numerico global de CP.
#   SEPOMEX asigna los CP por zonas geograficas contiguas, asi que la cercania numerica es un
#   proxy de cercania fisica (el archivo no trae coordenadas).
# - Peso = costo base por nivel administrativo + brecha numerica normalizada:
#     mismo municipio            -> 1
#     mismo estado, otro mun.    -> 5
#     distinto estado            -> 20
#   brecha = min(|cp_a - cp_b| / 100, 10). Cruzar municipio o estado "cuesta" mas que moverse
#   dentro del mismo municipio.

K_NEIGHBORS = 3
COST_SAME_MUNICIPIO = 1.0
COST_SAME_STATE = 5.0
COST_OTHER_STATE = 20.0
GAP_DIVISOR = 100.0
GAP_CAP = 10.0


class PathResult:
    __slots__ = ("distance", "path")

    def __init__(self, distance, path):
        self.distance = distance
        self.path = path


class _Entry:
    __slots__ = ("dist", "node")

    def __init__(self, dist, node):
        self.dist = dist
        self.node = node


class Graph:
    def __init__(self, cps, municipios, estados, colonias, start, to, weight):
        self.cps = cps
        self.municipios = municipios
        self.estados = estados
        self.colonias = colonias
        self._start = start
        self._to = to
        self._w = weight
        self.n_nodes = len(cps)
        self.n_edges = len(to) // 2

    # ---- busqueda de nodo por CP (busqueda binaria sobre CP ordenados, sin dict)
    def find(self, cp):
        lo = 0
        hi = self.n_nodes - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            v = self.cps[mid]
            if v == cp:
                return mid
            if v < cp:
                lo = mid + 1
            else:
                hi = mid - 1
        return -1

    def neighbors(self, cp):
        out = DynamicArray()
        i = self.find(cp)
        if i < 0:
            return out
        for e in range(self._start[i], self._start[i + 1]):
            out.append((self.cps[self._to[e]], self._w[e]))
        return out

    # ---- BFS limitado a N saltos
    def bfs_n_hops(self, cp, n):
        out = DynamicArray()
        src = self.find(cp)
        if src < 0 or n < 0:
            return out
        hops = _new_buffer(self.n_nodes)
        queue = _new_buffer(self.n_nodes)
        head = 0
        tail = 0
        hops[src] = 0
        queue[tail] = src
        tail += 1
        while head < tail:
            u = queue[head]
            head += 1
            if hops[u] == n:
                continue
            for e in range(self._start[u], self._start[u + 1]):
                v = self._to[e]
                if hops[v] is None:
                    hops[v] = hops[u] + 1
                    queue[tail] = v
                    tail += 1
        for i in range(tail):
            out.append((self.cps[queue[i]], hops[queue[i]]))
        return out

    # ---- fuerza bruta para comparar: N rondas relajando TODAS las aristas
    def bfs_n_hops_bruteforce(self, cp, n):
        out = DynamicArray()
        src = self.find(cp)
        if src < 0 or n < 0:
            return out
        hops = _new_buffer(self.n_nodes)
        hops[src] = 0
        for r in range(n):
            for u in range(self.n_nodes):
                if hops[u] == r:
                    for e in range(self._start[u], self._start[u + 1]):
                        v = self._to[e]
                        if hops[v] is None:
                            hops[v] = r + 1
        for i in range(self.n_nodes):
            if hops[i] is not None:
                out.append((self.cps[i], hops[i]))
        return out

    # ---- ruta mas corta (Dijkstra con Min-Heap propio)
    def shortest_path(self, cp_a, cp_b):
        s = self.find(cp_a)
        t = self.find(cp_b)
        if s < 0 or t < 0:
            return None
        n = self.n_nodes
        dist = _new_buffer(n)
        prev = _new_buffer(n)
        done = _new_buffer(n)
        heap = MinHeap(len(self._to) + 2, lambda a, b: a.dist < b.dist)
        dist[s] = 0.0
        heap.push(_Entry(0.0, s))
        while len(heap) > 0:
            cur = heap.pop()
            u = cur.node
            if done[u]:
                continue
            done[u] = True
            if u == t:
                break
            for e in range(self._start[u], self._start[u + 1]):
                v = self._to[e]
                nd = cur.dist + self._w[e]
                if dist[v] is None or nd < dist[v]:
                    dist[v] = nd
                    prev[v] = u
                    heap.push(_Entry(nd, v))
        if dist[t] is None:
            return None
        path = DynamicArray()
        node = t
        while node is not None:
            path.append(self.cps[node])
            node = prev[node]
        i = 0
        j = len(path) - 1
        while i < j:
            path[i], path[j] = path[j], path[i]
            i += 1
            j -= 1
        return PathResult(dist[t], path)

    def describe(self, cp):
        i = self.find(cp)
        if i < 0:
            return None
        return "%s (%s, %s)" % (self.cps[i], self.municipios[i], self.estados[i])


def _edge_weight(mun_a, est_a, cp_a, mun_b, est_b, cp_b):
    if est_a != est_b:
        base = COST_OTHER_STATE
    elif mun_a != mun_b:
        base = COST_SAME_STATE
    else:
        base = COST_SAME_MUNICIPIO
    gap = abs(int(cp_a) - int(cp_b)) / GAP_DIVISOR
    if gap > GAP_CAP:
        gap = GAP_CAP
    return base + gap


def build_graph(records, k=K_NEIGHBORS):
    n_rec = len(records)
    work = _new_buffer(n_rec)
    for i in range(n_rec):
        work[i] = records[i]
    merge_sort(work, key=lambda r: r.cp)

    cps = DynamicArray()
    municipios = DynamicArray()
    estados = DynamicArray()
    colonias = DynamicArray()
    for i in range(n_rec):
        r = work[i]
        if not r.cp.isdigit():
            continue
        if len(cps) == 0 or cps[-1] != r.cp:
            cps.append(r.cp)
            municipios.append(r.municipio)
            estados.append(r.estado)
            colonias.append(r.colonia)
    n = len(cps)

    # aristas no dirigidas en formato CSR (arreglos planos)
    deg = _new_buffer(n + 1)
    for i in range(n + 1):
        deg[i] = 0
    for i in range(n):
        for d in range(1, k + 1):
            j = i + d
            if j < n:
                deg[i] += 1
                deg[j] += 1
    start = _new_buffer(n + 1)
    start[0] = 0
    for i in range(n):
        start[i + 1] = start[i] + deg[i]
    total = start[n]
    to = _new_buffer(total)
    w = _new_buffer(total)
    fill = _new_buffer(n)
    for i in range(n):
        fill[i] = start[i]
    for i in range(n):
        for d in range(1, k + 1):
            j = i + d
            if j < n:
                wt = _edge_weight(municipios[i], estados[i], cps[i], municipios[j], estados[j], cps[j])
                to[fill[i]] = j
                w[fill[i]] = wt
                fill[i] += 1
                to[fill[j]] = i
                w[fill[j]] = wt
                fill[j] += 1
    return Graph(cps, municipios, estados, colonias, start, to, w)
