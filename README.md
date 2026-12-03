# MéridaSearch

Motor de búsqueda y análisis sobre el catálogo de códigos postales de México (`CPdescarga.xls`,
≈160 mil asentamientos, 32 estados). Todas las estructuras de datos son propias (sin `dict`,
`list.sort`, `heapq`, etc. dentro de las estructuras): arreglos, hash table, BST/AVL, Trie,
pilas, colas, heaps, ordenamientos y grafo.

## Estructura del repo

```
Data/CPdescarga.xls        catálogo oficial (una hoja por estado)
src/
  storage.py               DynamicArray (crece x2) y FixedArray (tamaño fijo)
  models.py                PostalRecord + normalize_text / normalize_cp
  loader.py                parser TOLERANTE a archivos sucios (xls, xlsx, csv/txt)
  indexes.py               HashTable (FNV-1a, encadenamiento), BST, AVL, Trie (+ búsqueda difusa)
  sorting.py               insertion / merge / heap sort, multi-llave, MinHeap, Top-K
  graph.py                 grafo de CP, BFS a N saltos, Dijkstra
  history.py               Stack, Queue, History (undo/redo), BatchQueue
  engine.py                integra todo: Engine.run / undo / redo / run_batch
  cli.py                   línea de comandos (doctor, check, repair, shell, consultas)
test/                      126 tests (pytest), incluye fuzzing de archivos corruptos
benchmarks/                run_benchmarks.py, bst_vs_avl.py y results/ (CSV + gráficas)
tools/simular_csv_sucio.py genera un CSV dañado para practicar la reparación
```

## Instalación (Windows / PowerShell)

```powershell
git clone https://github.com/IkSteps/Project-M-ridaSearch.git
cd Project-M-ridaSearch
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m src.cli doctor
```

`doctor` revisa Python, librerías y que exista `Data\CPdescarga.xls`; si falta algo imprime el comando exacto
para arreglarlo. Todos los comandos se ejecutan desde la carpeta raíz del repo.

## Uso

```powershell
python -m src.cli shell Data\CPdescarga.xls        # consola interactiva (recomendado)
python -m src.cli cp 97000                         # búsqueda exacta
python -m src.cli range 97000 97100                # rango de CP
python -m src.cli prefix san an                    # autocompletar colonia
python -m src.cli fuzzy sn angel                   # colonia aproximada (tolera errores)
python -m src.cli hops 97000 2                     # CP a 2 saltos en el grafo
python -m src.cli route 97000 97100                # ruta más corta
python -m src.cli top 10                           # municipios con más colonias
```

En `shell` además existen `undo`, `redo`, `history`, `queue <consulta>` + `batch` (lote en cola FIFO) y `stats`.

Desde Python:

```python
from src.engine import Engine
from src.history import Query

eng = Engine.from_file("Data/CPdescarga.xls")      # tarda ≈3 s; los índices se construyen al primer uso
print(eng.format(Query("cp", "97000"), eng.run(Query("cp", "97000"))))
eng.undo(); eng.redo()
eng.enqueue(Query("prefix", "san an")); eng.enqueue(Query("cp", "xx"))
for q, resultado, error in eng.run_batch():       # un error NO detiene el lote
    print(q, error or "ok")
```

## Tests y benchmarks

```powershell
python -m pytest                                   # 126 tests (≈15 s)
python benchmarks\run_benchmarks.py                # 1k / 10k / 50k / completo (≈30 s) -> benchmarks\results\
python benchmarks\run_benchmarks.py --quick        # solo 1k y 10k
python benchmarks\bst_vs_avl.py --skip-full-bst    # BST vs AVL
```

Resultados con el dataset completo (159,527 registros, Python 3.12):

| Operación | Tiempo |
|---|---|
| Carga del `.xls` (32 hojas) | 2.7 s |
| Construir Hash / AVL / Trie / Grafo | 0.3 s / 0.8 s / 1.8 s / 1.1 s |
| Merge sort / Heap sort por CP | 0.86 s / 1.07 s |
| Insertion sort (10,000) | ≈5.8 s (se omite en 50k+) |
| Ordenar por estado → municipio → colonia → CP | 1.8 s |
| Top-10 con Min-Heap vs ordenar todo | 0.03 s vs 1.13 s |
| Búsqueda exacta (hash) vs recorrido lineal | < 0.1 ms vs 13 ms |
| Rango de CP (AVL) vs lineal | 0.1 ms vs 22 ms |
| Autocompletar (Trie) vs lineal | 0.1 ms vs 19 ms |

## Diseño en una pantalla

* **HashTable**: FNV-1a de 32 bits, encadenamiento con nodos propios, se duplica al pasar de carga 0.7. Un CP guarda
  la lista de índices de todas sus colonias.
* **BST / AVL**: clave = CP entero. El BST es iterativo (con datos ordenados degenera en lista); el AVL rebalancea con
  rotaciones LL/RR/LR/RL y es el índice por defecto. `range(lo, hi)` es O(h + k).
* **Trie**: hijos como lista enlazada ordenada (sin `dict`), recorrido iterativo, autocompletado en orden alfabético y
  búsqueda difusa por distancia de Levenshtein con poda (booster).
* **Ordenamientos**: insertion (cuadrático), merge (divide y vencerás, estable), heap sort, multi-llave y Top-K con
  Min-Heap de tamaño k: O(n log k).
* **Grafo**: nodo = CP único; cada CP se une a sus 3 siguientes en orden numérico (SEPOMEX asigna los CP por zonas
  contiguas, el archivo no trae coordenadas). Peso = 1 (mismo municipio) / 5 (otro municipio) / 20 (otro estado) +
  brecha numérica normalizada (máx. 10). BFS limitado a N saltos y Dijkstra con Min-Heap propio.
* **Historial**: `History` navega consultas con dos pilas (undo/redo); `BatchQueue` ejecuta consultas en orden FIFO y
  un fallo individual no detiene el lote. Una consulta inválida nunca ensucia el historial.
* **Carga**: `loader.py` solo usa `set` para descartar duplicados (limpieza, fuera del motor); `xlrd`, `openpyxl` y `csv`
  son únicamente lectores de archivo.

---

# Si algo falla con el CSV (guía rápida de emergencia)

**Regla de oro:** ningún error de datos debería mostrar un traceback. El programa dice qué pasó y qué comando correr.
Orden recomendado cuando llegue un archivo nuevo:

```powershell
python -m src.cli doctor                                   # 1) ¿el entorno está bien?
python -m src.cli check ruta\archivo.csv --rejected rechazadas.csv   # 2) diagnóstico y filas malas
python -m src.cli repair ruta\archivo.csv limpio.csv       # 3) copia limpia (UTF-8, delimitador |)
python -m src.cli shell limpio.csv                         # 4) usar el archivo limpio
```

`check` indica formato detectado, codificación, delimitador, cuántas filas se cargaron/rechazaron y **por qué**
(`rechazadas.csv` se abre en Excel). Todo se detecta por contenido, no por extensión.

## Qué repara solo el cargador (no tienes que hacer nada)

Delimitador `|` `,` `;` o tabulador · UTF-8 con/sin BOM, UTF-16, cp1252, latin-1 · acentos rotos (`MÃ©rida` → `Mérida`) ·
CP sin cero inicial (`1000` → `01000`), `1000.0`, `'97000`, `97 000` · encabezado en cualquier línea o con otros nombres
(`CP`, `Código Postal`, `Colonia`, `Municipio`…) · archivo **sin** encabezado (si las 5 columnas van en orden oficial) ·
bytes NUL y caracteres de control · espacios raros · comillas sin cerrar · filas cortas/largas · líneas en blanco ·
encabezados repetidos · celdas de error de Excel · textos gigantes (se truncan a 200) · `.csv` renombrado a `.xls`.

## Errores comunes y comando para resolverlos

| Lo que ves | Causa | Qué ejecutar |
|---|---|---|
| `Falta la librería xlrd ...` / `No module named 'xlrd'` | no se instalaron dependencias | `python -m pip install -r requirements.txt` |
| `Falta la librería openpyxl` (archivo `.xlsx`) | falta para leer xlsx | `python -m pip install openpyxl` |
| `No module named pytest` | falta pytest | `python -m pip install pytest` |
| `'python' no se reconoce como comando` | Python fuera del PATH | `py -m pip install -r requirements.txt` y usa `py -m src.cli ...` |
| `... execution of scripts is disabled` al activar el venv | política de PowerShell | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y luego `.\.venv\Scripts\Activate.ps1` |
| `No module named 'src'` | estás fuera de la raíz del repo | `cd ruta\Project-M-ridaSearch` y usa `python -m src.cli ...` (no `python src\cli.py`) |
| `No existe el archivo: ...` | ruta o nombre mal | `dir Data` · `git pull origin main` · en OneDrive: clic derecho → *Mantener siempre en este dispositivo* |
| `El archivo está vacío (0 bytes)` | copia incompleta / OneDrive sin sincronizar | volver a copiar o descargar el archivo |
| `PermissionError` / `Error de lectura` | el archivo está abierto en Excel | cerrar Excel; `icacls ruta\archivo.csv` |
| `El archivo es en realidad HTML/PDF` | descarga web guardada como `.xls` | abrir en Excel → *Guardar como* → CSV UTF-8, luego `python -m src.cli check nuevo.csv` |
| `No se pudo abrir el .xls (XLRDError)` | `.xls` dañado | abrir en Excel y guardar como CSV UTF-8 (o `soffice --headless --convert-to csv archivo.xls` si tienes LibreOffice) |
| `No se encontró encabezado ni columnas reconocibles` | la primera fila no tiene las columnas | la fila debe ser `d_codigo\|d_asenta\|d_tipo_asenta\|D_mnpio\|d_estado` (o `CP;Colonia;...`). Corrígela en un editor y repite `check` |
| `ninguna fila es válida` | CP no numéricos o columnas movidas | `python -m src.cli check archivo.csv --rejected rechazadas.csv` y abre `rechazadas.csv` |
| Aviso `más del 20% de las filas fueron rechazadas` | archivo muy dañado | revisar `rechazadas.csv`; si son filas truncadas usar `repair` y revisar el origen |
| Acentos raros en la terminal (`Ã©`, `?`) | consola sin UTF-8 | `chcp 65001` · el programa ya fuerza UTF-8 en su salida |
| `MemoryError` / se traba | archivo enorme | `python benchmarks\run_benchmarks.py --quick` · recorta: `Get-Content grande.csv -TotalCount 50000 \| Set-Content parte.csv` |
| `Error: CP inválido ...` en una consulta | CP mal escrito (debe ser 01000–99999) | corregir el CP; el historial no se afecta |
| `Error: el CP xxxxx no está en el grafo` | ese CP no existe en el archivo cargado | `python -m src.cli cp xxxxx` para verificar |
| `Error inesperado (...)` | bug no previsto | `python -m src.cli --debug <comando>` y mandar la salida completa al equipo |

Para duplicados exactos (mismo CP, colonia, municipio y estado): `--duplicates drop` en `check`, `repair`, `shell` y consultas.

## Practicar antes de la ronda sorpresa

```powershell
python tools\simular_csv_sucio.py sucio.csv 0.10      # archivo con 10% de filas dañadas (cp1252, ';', basura al inicio)
python -m src.cli check sucio.csv --rejected rechazadas.csv
python -m src.cli repair sucio.csv limpio.csv
python -m src.cli check limpio.csv                    # debe decir: El archivo está limpio.
python -m pytest test\test_loader_robust.py           # 54 casos de archivos rotos + fuzzing
```

## Git (problemas típicos del equipo)

| Mensaje | Qué ejecutar |
|---|---|
| `rejected ... (non-fast-forward)` | `git pull origin main --no-rebase` y luego `git push origin main` |
| `CONFLICT` en un archivo | `git status` · editar el archivo, borrar `<<<<<<<`, `=======`, `>>>>>>>` · `git add .` · `git commit` |
| conservar la versión del compañero en un conflicto | `git checkout --theirs ruta\archivo` · `git add ruta\archivo` |
| cancelar un merge a medias | `git merge --abort` |
| `403` / `Permission denied` al hacer push | pedir acceso en *Settings → Collaborators* y borrar credenciales viejas en el Administrador de credenciales de Windows |
| se subieron `.pyc` | `git rm -r --cached --ignore-unmatch src\__pycache__ test\__pycache__` y commit (ya están en `.gitignore`) |
