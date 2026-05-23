# Notas del proyecto — matching_pipeline

## `preparacion_index_candidates()` NO es una etapa del pipeline

Es preparación offline. Se llama **una sola vez**:

```
                 preparacion_index_candidates()  (UNA vez)
                 ==========================================
CANDIDATE_PROFILES
       │
       ├── extract_record_to_text()             ← convierte dict a texto
       ├── [opcional: extract_features() LLM]   ← extrae tags
       │
       ├── search_build_embeddings()            ← Gemini: texto → vector
       └── search_build_faiss_index()           ← guarda vectores en FAISS
                                                   (listo para búsquedas rápidas)
```

Reusa funciones de extract/search por practicidad, pero es **setup**, no etapa 1.
Es como cargar la base de datos antes de hacer queries.

---

## Las 4 etapas ESRC reales solo ocurren en `match_one()`

```
              match_one()  (por CADA query)
              ==============================
QUERY_PROFILE
    │
    ├── EXTRACT:   extract_record_to_text() + extract_features()  [Groq]
    ├── SEARCH:    search_build_embeddings() + search_nearest()   [Gemini + FAISS]
    ├── REASON:    reason_match()                                 [Groq]
    └── CALIBRATE: calibrate_classify()

    └── return MatchResult
```

---

## Stack de modelos

| Componente | Modelo |
|-----------|--------|
| Chat | Groq — `llama-3.3-70b-versatile` |
| Embeddings | Gemini — `gemini-embedding-001` (3072 dims) |
| Búsqueda | FAISS `IndexFlatIP` (inner product ≈ cosine) |

---

## Prompt dual: ERP vs Paper

Cada script de etapa tiene dos prompts — `_AJE` (ERP) y el genérico (Paper/usuarios):

| Script | `_AJE` | Genérico |
|--------|--------|----------|
| `extract.py` | RFC, razón social, giro... | Profesión, ciudad, hobbies, valores... |
| `reason.py` | RFC/NIT idéntico, nombre similar... | Ubicación, profesión, hobbies concurrentes... |

Las funciones usan el genérico por defecto. Para ERP: cambiar manualmente a `_AJE`.

---

## Convención de nombres

- **Funciones de etapa**: prefijadas con el nombre de la etapa (`extract_`, `search_`, `reason_`, `calibrate_`)
- **Funciones de LLM**: `groq_chat()` y `gemini_embed()` — el nombre del modelo es explícito en cada call site

---
---

## `extract_record_to_text()` + `FIELD_MAP`

`FIELD_MAP` controla **qué campos se extraen y con qué etiqueta**.
La iteración va sobre las claves de `FIELD_MAP`, no sobre las del registro:

```python
r = {
    "id": "linkedin_101",        # ← IGNORADO (no está en FIELD_MAP)
    "texto": "Aerospace Engineer at Boeing...",
}

FIELD_MAP = {"texto": "Perfil"}

for field, label in field_map.items():
    # field="texto"  →  r.get("texto")  →  "Aerospace Engineer..."
    # label="Perfil" →  "Perfil: Aerospace Engineer..."
    value = r.get(field)
    lines.append(f"{label}: {value}")
```

Dos funciones de `FIELD_MAP`:
1. **Filtro**: si `r` tiene 20 campos y `FIELD_MAP` solo 3, solo salen esos 3
2. **Etiqueta**: `"texto"` → `"Perfil"` da contexto semántico al LLM

En ERP la utilidad es más visible — `FIELD_MAP` denso con `"razon_social"→"Razon Social"`,
`"rfc"→"RFC"`, etc. En el paper es más simple (`{"texto":"Perfil"}`) porque los datos
ya vienen como texto libre.

---
## `extract_features()` por dentro: qué se envía a Groq

```python
def extract_features(record_text: str) -> list[str]:
    from .llm import groq_chat

    response = groq_chat(
        messages=[
            {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
            {"role": "user", "content": f"Registro:\n{record_text}"},
        ],
        temperature=0.1,
        max_tokens=200,
    )
    return [t.strip() for t in response.split(",") if t.strip()]
```

Esto produce un JSON que viaja a `https://api.groq.com/openai/v1/chat/completions`:

```json
{
    "model": "llama-3.3-70b-versatile",
    "messages": [
        {"role": "system", "content": "Eres un asistente que extrae rasgos..."},
        {"role": "user", "content": "Registro:\nPerfil: Aerospace Engineer..."}
    ],
    "max_tokens": 200,
    "temperature": 0.1
}
```


### Serialización y tokenización (llama-3.3, BPE, ~128k vocab)

El modelo serializa los mensajes a formato entrenamiento:

```sql
<|system|>
Eres un asistente que extrae rasgos distintivos de perfiles de usuarios...

<|user|>
Registro:
Perfil: Aerospace Engineer at Boeing (2017-present). Wing design...

<|assistant|>
```

Cada palabra se tokeniza con Byte Pair Encoding — palabras frecuentes son 1 token,
palabras compuestas o en otros idiomas se parten en subpalabras:

```sql
<|system|>          → [128006]
Eres                → [14219]           (1 token — palabra frecuente)
un                  → [896]
asistente           → [8582, 1606, 234] (3 tokens — no está en el vocab)
que                 → [1070]
extrae              → [12987]
rasgos              → [3412, 1509]      (2 tokens)
distintivos         → [4723, 1678, 934] (3 tokens)
...
Aerospace           → [78042]           (1 token — nombre propio)
_Engineer           → [198, 45678, 901] (3 tokens — "er", "ospace", " _Engineer")
at                  → [612]
_Boeing             → [374, 88901]      (2 tokens)
```

Resultado: ~200-300 tokens de entrada. El transformer recibe:

```
[128006, 14219, 896, 8582, 1606, 234, ..., 128007, ..., 78042, 198, 45678, 901, 612, 374, 88901, ...]
```

### Predicción autoregresiva: dos fases

**Fase 1 — Prefill (todo el perfil de golpe, una sola pasada):**

```
Entrada completa: [128006, 14219, 896, 8582, ..., 78042, ..., todo el perfil]
                         │
                    ┌────▼────┐
                    │ Self-   │  ← cada token mira a TODOS los demás en paralelo
                    │attention│     "boeing" puede mirar a "aerospace" 3 líneas arriba
                    └────┬────┘
                         ▼
              representación del texto COMPLETO (matriz de contexto)
```

La self-attention permite que cada token "atienda" a cualquier otro. El token de
"boeing" en el perfil se relaciona con "aerospace", "Portland", "787", "wing design".
Todo en una sola pasada. Esto es lo que permite que el modelo "lea todo el perfil"
antes de generar.

**Fase 2 — Decode (token por token):**

```
t=1:  contexto_completo                              →  P(vocab)  →  argmax  →  "a"        [264]
t=2:  contexto_completo + [264]                      →  P(vocab)  →  argmax  →  "erospace" [45678]
t=3:  contexto_completo + [264, 45678]               →  P(vocab)  →  argmax  →  "_eng"     [3321]
t=4:  contexto_completo + [264, 45678, 3321]         →  P(vocab)  →  argmax  →  "ineer"    [9981]
t=5:  contexto_completo + [264, 45678, 3321, 9981]   →  P(vocab)  →  argmax  →  ","        [11]
t=6:  contexto_completo + [264, ..., 11]             →  P(vocab)  →  argmax  →  " bo"      [1234]
t=7:  contexto_completo + [264, ..., 1234]           →  P(vocab)  →  argmax  →  "eing"     [5678]
...
t=N:  contexto_completo + [264, ..., último_token]   →  P(vocab)  →  argmax  →  <|eot|>   [128009]
```

Cada nuevo token se condiciona en el perfil completo + todo lo que ya generó. El
modelo **no selecciona** ni distingue "importante" de "no importante" — genera todo
el texto: sustantivos, comas, espacios. La "selección de rasgos relevantes" no está
en el modelo, está en el **prompt**:

```
"Prioriza: profesion, ubicacion especifica, hobbies profundos..."
"IGNORA: tono sarcastico, intereses genericos..."
```

El modelo, entrenado en millones de textos, aprendió que cuando el system prompt dice
"extrae rasgos distintivos", la continuación más probable es una lista de sustantivos
separados por coma. No porque "entienda" gramática — porque **vio ese patrón** en los
datos de entrenamiento: prompts de extracción → respuestas con tags.

Toda la "inteligencia" está en la distribución de probabilidad que aprendió durante
el entrenamiento. En inferencia solo hace `argmax` token por token.

`max_tokens=200` es un techo de seguridad — normalmente el modelo se detiene antes
al predecir `<|eot|>` (end of turn, token 128009).

### De tokens a tags de Python

```
Tokens: [264, 45678, 3321, 9981, 11, 1234, 5678, ..., 128009]
   ↓ tokenizer.decode()
"aerospace_engineer, boeing, portland_oregon, wing_design, dog_owner"
   ↓ Python split + strip
["aerospace_engineer", "boeing", "portland_oregon", "wing_design", "dog_owner"]
```

A diferencia de `reason_match()` que usa `json_mode=True`, aquí el prompt simplemente
instruye *"Solo devuelve la lista de tags, nada mas"* — no hay tool calling ni JSON
estructurado. El split por coma es suficiente.

---

### Por qué `", ".join(tags)` no es redundante: sanitización

`extract_features()` (`extract.py:76-84`) devuelve tags crudos del LLM, que puede
incluir espacios extra, comas vacías o tags sueltos:

```python
# extract_features() en extract.py:84
return [t.strip() for t in response.split(",") if t.strip()]
# response = "aerospace_engineer,  boeing, , portland_oregon,"
#               ↓ split(",")  →  ["aerospace_engineer", "  boeing", " ", " portland_oregon", ""]
#               ↓ strip()     →  ["aerospace_engineer", "boeing", "", "portland_oregon", ""]
#               ↓ if t.strip() → ["aerospace_engineer", "boeing", "portland_oregon"]
```

`", ".join(tags)` en `pipeline.py:54` no es ida y vuelta — es **normalización**:

```python
# pipeline.py:54
text = ", ".join(tags)
# ["aerospace_engineer", "boeing", "portland_oregon"]
#   ↓ ", ".join()
# "aerospace_engineer, boeing, portland_oregon"   ← limpio, un solo string para embeker
```


 
### Cómo se llenan `_candidate_texts` e `_candidate_ids`

Por cada registro `r` se guardan dos valores en arrays paralelos (mismo índice):

```python
# r = {"id": "linkedin_101", "texto": "Aerospace Engineer at Boeing..."}

tags = extract_features("Perfil: Aerospace Engineer at Boeing...")
# → ["aerospace_engineer", "boeing", "portland_oregon", "wing_design", "dog_owner"]

text = ", ".join(tags)
# → "aerospace_engineer, boeing, portland_oregon, wing_design, dog_owner"

self._candidate_texts.append(text)

self._candidate_ids.append(str(r.get(id_field, "")))
#_candidate_ids[0] = "linkedin_101"
```

| índice | `_candidate_ids[i]` | `_candidate_texts[i]` |   |
|--------|--------------------|----------------------|-------------------------------|
| 0 | `"linkedin_101"` | `"aerospace_engineer, boeing, portland_oregon, ..."` |  |
| 1 | `"linkedin_102"` | `"software_engineer, austin_texas, go_rust, ..."` |   |
| 2 | `"linkedin_103"` | `"nurse, miami_florida, ironman, catolica, ..."` |   |

## Gemini Embedding NO es un LLM — es un Encoder

| | **Gemini Embedding** | **Llama 3.3 (Groq)** |
|---|---|---|
| Tipo | **Encoder** | **Decoder** (autoregresivo) |
| Entrada | texto | texto |
| Salida | 1 vector fijo de 3072 floats | secuencia de tokens (texto) |
| Predice | nada — solo codifica | token por token |
| Fases | solo Prefill (1 pasada) | Prefill + Decode (N pasadas) |

**Código relevante:**

```python
# llm.py:40 — no es un modelo de chat, es de embedding
EMBED_MODEL = "gemini-embedding-001"

# llm.py:50-54 — llama a embed_content, NO a chat.completions
def gemini_embed(texts: list[str]) -> list[list[float]]:
    client = _get_embed_client()
    resp = client.models.embed_content(model=EMBED_MODEL, contents=texts)
    return [e.values for e in resp.embeddings]

# search.py:20-22 — recibe _candidate_text y produce vectores
def search_build_embeddings(_candidate_text: list[str]) -> np.ndarray:
    embeddings = []
    for i in range(0, len(_candidate_text), batch_size):
        batch = _candidate_text[i : i + batch_size]
        embeddings.extend(gemini_embed(batch))
    return np.array(embeddings, dtype=np.float32)
```

Flujo:

```
_candidate_text = "aerospace_engineer, boeing, portland_oregon..."
        │
   ┌────▼────┐
   │ Encoder │  → 1 pasada, sin predicción, sin <|assistant|>
   │ Gemini  │     Solo comprime semántica en números
   └────┬────┘
        │
   [0.023, -0.451, 0.789, ..., 0.312]   ← 3072 floats
```

1. Tokenización — el texto se parte en subpalabras (tokens), no palabras completas. "aerospace_engineer" podría ser 3-4 tokens.
2. Self-attention (lo clave) — cada token mira a TODOS los demás. El vector de "boeing" se ve influenciado por "aerospace_engineer", "portland_oregon", "wing_design"... La misma palabra "boeing" en otro contexto daría un vector distinto. Es contextual, no una tabla de lookup palabra→float.
3. Pooling — al final, todos los vectores de tokens se comprimen en un solo vector de 3072 floats (via mean pooling o CLS token). Esa es la "huella semántica" del texto completo.
4. 1 sola pasada — a diferencia de Llama (decoder autoregresivo que genera token por token), el encoder hace prefijo + self-attention + pooling en una pasada. Sin <|assistant|>, sin predicción.
En resumen: no es palabra → float, es texto_completo → interacciones_via_attention → 1_vector_de_3072 que codifica el significado global del texto.

No genera tokens, no razona. Solo comprime el significado del texto en un vector.
Esa es la diferencia entre "embeker" (gemini_embed) y "razonar" (groq_chat).

---



## `search_build_embeddings()` — procesamiento por lotes

Con 250 candidatos, 3 lotes (batch_size=100):

```python
# batch 0 → _candidate_text[0:100]   → gemini_embed() → 100 vectores
# batch 1 → _candidate_text[100:200] → gemini_embed() → 100 vectores
# batch 2 → _candidate_text[200:250] → gemini_embed() → 50 vectores
```

`gemini_embed()` devuelve `list[list[float]]`, `embeddings.extend()` aplana los lotes
en una sola lista, y `np.array()` convierte todo a matriz:

```python
embeddings = np.array([
    [0.023, -0.451, 0.789, ..., 0.312],   # candidato 0 → 3072 floats
    [-0.312, 0.098, 0.556, ..., 0.145],   # candidato 1 → 3072 floats
    [0.667, 0.001, -0.234, ..., -0.598],  # candidato 2 → 3072 floats
    ...                                     # ... hasta 250 filas
], dtype=np.float32)

embeddings.shape   # → (250, 3072)
```

Esa matriz es `self._candidate_embeddings`, que alimenta a FAISS (`search_build_faiss_index`).

---

## Q&A: Flujo interno de SEARCH (FAISS + embeddings)

### 1. ¿Qué normaliza `search_build_faiss_index`? ¿Columnas o filas?

Normaliza por **fila** (`axis=1`), no por columna:

```python
norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
```

Calcula la norma L2 de cada vector-candidato. El resultado es que cada vector queda con longitud 1:

```
fila 0: [0.023, -0.451, ..., 0.312]  →  norma ≈ 1.5  →  /1.5  →  vector unitario
fila 1: [-0.312, 0.098, ..., 0.145]  →  norma ≈ 1.2  →  /1.2  →  vector unitario
```

Así, `IndexFlatIP` (inner product) entre vectores unitarios equivale a **cosine similarity**.

### 2. Gemini Embedding: ¿codificar o decodificar?

No se "decodifica", se **codifica** (encode). El texto de cada candidato se codifica a un vector de embedding de 3072 dimensiones. En la jerga de NLP: el **encoder** (Gemini Embedding) mapea texto → vectores; el **decoder** (Llama) genera texto token por token.

### 3. `dim`, `IndexFlatIP`, producto punto

- **`dim`** = 3072, la cantidad de floats por vector (dimensionalidad del embedding de Gemini).
- **`IndexFlatIP`** = inner product (producto punto/escalar) **exacto** contra todos los vectores. Sin aproximación, sin clustering.
- Como los vectores están normalizados (norma = 1), `u · v = cos(u, v)` — es cosine similarity disfrazada de producto punto.

### 4. ¿`index` es un método de FAISS?

Es una **clase** (no método, no lista). Un objeto con estado interno:

```python
index = faiss.IndexFlatIP(3072)   # constructor: crea estructura vacía
index.add(vectors)                 # método: almacena los N vectores (N, 3072)
index.search(query, k)             # método: compara contra los N almacenados
```

Internamente guarda los vectores como una matriz y, al hacer `.search()`, calcula el producto punto del query contra **todos** — fuerza bruta exacta (por eso "Flat"). No es un `.append()` a una lista, es poblar la estructura para luego poder buscar.

### 5. ¿Dónde se hace el producto punto?

En `search.py:57`:

```python
distances, indices = faiss_index.search(query, min(top_k, faiss_index.ntotal))
```

Esa llamada dispara código **C++** dentro de FAISS que hace:

```
para cada vector[i] en index:
    score[i] = query · vector[i]    ← producto punto
devolver top_k con mayor score
```

No se ve en Python porque FAISS lo implementa en C++ compilado (con SIMD/AVX). La clase `IndexFlatIP` es un wrapper SWIG sobre `faiss::IndexFlatIP` de C++.

### 6. ¿Es necesario `faiss.IndexFlatIP(dim)` si el producto punto no ocurre en `search_build_faiss_index`?

Sí, es necesario porque **guarda los vectores** (`index.add(normalized)`) para que `search_nearest` los consulte después. El índice es el contenedor de los datos. Sin `search_build_faiss_index`, `search_nearest` no tendría contra qué comparar.

La separación es diseño: construyes el índice **una vez** con todos los candidatos, luego buscas **N veces** contra él. Si no usaras FAISS, tendrías que hacer `np.dot(query, candidates.T)` a mano.

### 7. ¿Qué forma tiene el índice al final de `search_build_faiss_index`?

Internamente es una matriz de forma **(N, 3072)**, donde N es el número de candidatos. Se puede inspeccionar con:

```python
faiss.vector_to_array(index.xb).reshape(N, 3072)
```

Es idéntica a la matriz `normalized` que se pasó a `index.add()`. Atributos visibles:
- `index.ntotal` → N (número de vectores guardados)
- `index.d` → 3072 (dimensionalidad)

### 8. ¿O sea que el índice es una matriz "optimizada"?

Sí. Internamente es una matriz (N, 3072) de floats. La "optimización" es que `.search()` hace el producto punto en C++ con instrucciones SIMD (AVX) en lugar de un loop en Python. Para N chico (cientos) es casi lo mismo que `np.dot(query, matriz.T)`; para N grande (cientos de miles) FAISS es más rápido. Pero conceptualmente: **una matriz con azúcar**.

### 9. ¿Cómo el producto punto recupera los más similares?

El embedding model (Gemini) fue entrenado para que textos semánticamente similares produzcan vectores que **apuntan en direcciones parecidas** en el espacio de 3072 dimensiones.

El producto punto mide qué tan alineados están dos vectores:

```
query · candidate = |query| × |candidate| × cos(ángulo)
```

Con vectores normalizados (`|query| = |candidate| = 1`):

```
query · candidate = cos(ángulo)
```

- Ángulo 0° (vectores paralelos) → cos=1 → textos idénticos
- Ángulo 90° (vectores ortogonales) → cos=0 → sin relación
- Ángulo 180° (opuestos) → cos=-1 → opuestos

El embedding aprendió durante entrenamiento que `"aerospace_engineer, boeing, portland"` y `"boeing_engineer, oregon"` deben estar **cerca** (ángulo pequeño ≈ coseno alto), mientras que `"aerospace_engineer"` y `"pastelero, oaxaca"` deben estar **lejos** (ángulo grande ≈ coseno bajo). FAISS solo calcula ese coseno para todos los candidatos y devuelve los de mayor puntaje.

---

### 10. `match_one()`: entradas y salidas de `search_nearest()`

En `pipeline.py:88-89`:

```python
# [0] extrae el único vector del batch  →  (3072,)
query_emb = search_build_embeddings([query_text])[0]

# (3072,) contra el índice con (N, 3072)
distances, indices = search_nearest(query_emb, self._faiss_index, top_k=15)
```

`search_nearest` (`search.py:40-58`) recibe:

| Parámetro | Forma | Contenido |
|-----------|-------|-----------|
| `query_embedding` | (3072,) | Vector embedding del query |
| `faiss_index` | `IndexFlatIP` con (N, 3072) | Todos los candidatos normalizados |
| `top_k` | int = 15 | Cuántos vecinos devolver |

Pasos internos:

1. **`reshape(1, -1)`** → (1, 3072) — FAISS espera batch
2. **Normaliza** el query (divide por su norma L2)
3. **`faiss_index.search(query, top_k)`** → producto punto contra los N candidatos (C++)
4. **`distances[0], indices[0]`** → `[0]` quita la dimensión batch, devuelve arrays 1D de largo top_k

Retorna:
- `distances` → array de 15 floats (cosine similarities: query vs top-15 candidatos)
- `indices` → array de 15 ints (posiciones en `_candidate_ids` y `_candidate_texts`)

Luego `match_one()` arma la lista `candidates` con esos 15 para pasársela a `reason_match()`.

### 11. ¿`faiss_index.search(query, k)` calcula `query · v_i` contra todos los candidatos?

Sí. `IndexFlatIP.search(query, k)` calcula `query · v_i` para **los N candidatos** (todos, sin excepción), luego ordena y devuelve solo los top-k. Por eso es "Flat": fuerza bruta, sin atajos, sin clustering.

```
query · v_0  = 0.12
query · v_1  = 0.87  ← top-1
query · v_2  = 0.34
query · v_3  = 0.76  ← top-2
...
query · v_N  = 0.05

→ devuelve scores = [0.87, 0.76, 0.65, ...] e indices = [1, 3, 7, ...] (top-15)
```

No "salta" candidatos. Evalúa todos, el top-k es solo el filtro de salida.

CORRECCIÓN: `faiss_index.search()` no devuelve los vectores `[v_1, v_3, ...]`, devuelve dos arrays: **distancias** (productos internos/cosenos) y **índices** (posiciones en la matriz de candidatos):

```
scores:  [0.87, 0.76, 0.65, ...]   ← productos punto (cosine similarities)
indices: [1, 3, 7, ...]            ← posiciones en la matriz de candidatos
```

### 12. ¿`distances[0]` devuelve solo el top-1?

No. `distances[0]` e `indices[0]` son arrays de **largo top_k (15)**. El `[0]` quita la **dimensión batch**, no selecciona el top-1:

```python
faiss_index.search(query, 15)
# → distances: [[0.87, 0.76, 0.65, 0.54, ...]]   ← batch (1, 15)
# → indices:   [[  1,    3,    7,   12, ...]]

distances[0]   # → [0.87, 0.76, 0.65, 0.54, ...]  ← los 15 scores
indices[0]     # → [1, 3, 7, 12, ...]              ← los 15 índices
```

`(1, 15)` → `(15,)`. Devuelve los **15** vecinos más cercanos, todos juntos.

### 13. `search_build_embeddings([query_text])[0]` — ¿por qué el `[0]` si solo hay un query?

`search_build_embeddings` **siempre** devuelve 2D aunque le pases un solo texto:

```python
search_build_embeddings(["aerospace_engineer, boeing..."])
# → np.array([[0.023, -0.451, 0.789, ...]])   # shape (1, 3072)
```

Es una "matriz" de **1 fila**. El `[0]` simplemente pela los `[]` de más:

```python
[0]  # → np.array([0.023, -0.451, 0.789, ...])   # shape (3072,)
```

No hay batch, no hay loop sobre queries — `match_batch` manda **uno** a la vez. El `[0]` es solo para bajar de 2D a 1D porque `search_nearest` espera `(3072,)`.

---

### 14. Loop `for dist, idx in zip(distances, indices)` — ¿para qué si el índice 0 ya es el mejor?

Porque no te quedás con el top-1 de FAISS. Le pasás los **15** a `reason_match()` para que el LLM los examine y elija:

```python
# pipeline.py:102
reason_result = reason_match(query_text, candidates)   # ← recibe los 15
```

FAISS da el más parecido por **embedding semántico** (score). Pero el LLM puede decidir que `candidates[3]` es mejor match que `candidates[0]` porque detecta coincidencias más finas que un vector no captura (mismo RFC, misma ciudad + mismo giro, etc.). El loop existe para armar la lista de 15, no para buscar al mejor — eso lo hace el LLM después.

### 15. ¿Qué forma tiene la lista `candidates` que arma ese loop?

Traduce los dos arrays paralelos de FAISS al formato que `reason_match()` espera:

```python
candidates = [
    {"id": "linkedin_101", "text": "aerospace_engineer, boeing, portland_oregon...", "score": 0.87},
    {"id": "linkedin_205", "text": "software_engineer, austin_texas...",             "score": 0.76},
    {"id": "linkedin_042", "text": "nurse, miami_florida, catolica...",              "score": 0.65},
    ...  # 15 dicts
]
```

Los candidatos vienen **ordenados de mejor a peor** desde FAISS (score descendente). `reason_match()` (`reason.py:44-46`) itera sobre esta lista para armar el prompt:

```python
for i, c in enumerate(candidates, 1):
    candidate_text += f"\nCANDIDATE {i} (ID={c['id']}):\n{c['text']}\n"
```

El `score` no lo usa `reason_match`, solo va de acompañante.

### 16. ¿Qué forma tiene `query_text` en `match_one()`?

Es un **string**, puro texto. Depende de si `use_llm_extract` está activo:

- **`True` (default)**: tags del LLM unidos por coma — `"aerospace_engineer, boeing, portland_oregon, wing_design, dog_owner"`
- **`False`**: texto crudo de `extract_record_to_text()` — `"Perfil: Aerospace Engineer at Boeing (2017-present). Wing design..."`

Ese string viaja a dos lugares:
1. A `search_build_embeddings([query_text])` → vector
2. A `reason_match(query_text, candidates)` → prompt del LLM

```python
# reason.py:48
user_msg = f"QUERY:\n{query_text}\n{candidate_text}"
```

### 17. `response`, `result`, `result["confidence"]`, `result` final — formas

Suponiendo que el LLM responde `{"candidato": 3, "confianza": 87, "razon": "misma ciudad y mismo RFC"}`:

```python
# response (str, JSON crudo del LLM)
"{'candidato': 3, 'confianza': 87, 'razon': 'misma ciudad y mismo RFC'}"

# result (dict, tras json.loads)
{"candidato": 3, "confianza": 87, "razon": "misma ciudad y mismo RFC"}

# result["confidence"] (float, recién creado, normalizado 0-100 → 0-1)
0.87

# result (dict final, ahora con 4 keys)
{
    "candidato": 3,
    "confianza": 87,       ← original (int string)
    "razon": "misma ciudad y mismo RFC",
    "confidence": 0.87     ← nueva key (float normalizado)
}
```

Luego en `match_one()`:

```python
reason_result = reason_match(query_text, candidates)    # ← ese dict
match_idx   = reason_result.get("candidato")            # → 3
confidence  = reason_result.get("confidence", 0)         # → 0.87
reason_text = reason_result.get("razon", "")             # → "misma ciudad y..."
```

---

### 18. ¿`calibrate_classify(confidence)` necesita algo más que un float?

No. Solo necesita el número. Son dos `if` contra umbrales fijos (`config.py`):

```
confidence >= 0.85  →  "auto"
confidence >= 0.50  →  "review"
else                →  "manual"
```

No necesita candidatos, ni query, ni nada más. El LLM ya evaluó todo y emitió un número. `calibrate_classify` es solo un clasificador numérico que decide **qué hacer** con ese match.

Nota: los umbrales están en `config.py` por convención (un solo lugar visible para modificarlos), no por necesidad técnica. Podrían estar en `calibrate.py`. Y `calibrate_classify` mismo podría estar en `pipeline.py`. Es solo separación de responsabilidades para legibilidad.

### 19. ¿`candidates[match_idx - 1]` — por qué el `- 1`?

El LLM responde con índice **1-based** porque el prompt enumera `CANDIDATE 1`, `CANDIDATE 2`, ...:

```
CANDIDATE 1 (ID=linkedin_101):
CANDIDATE 2 (ID=linkedin_205):
...
```

Entonces:
- **`match_idx - 1`** — convierte 1-based → 0-based para indexar la lista Python
- **`1 <= match_idx <= len(candidates)`** — valida que el LLM no alucinó un índice fuera de rango
- **`match_idx is not None`** — cubre el caso donde el LLM respondió `"NINGUNO"`

### 20. Forma de `MatchResult` final

```python
MatchResult(
    query_id="insumo_001",                               # str
    query_text="acero_inoxidable, calibre_16, ...",      # str (tags unidos por coma)
    candidate_id="prod_482",                              # str | None
    candidate_text="acero_inoxidable, lamina, ...",       # str | None
    confidence=0.87,                                      # float (0-1)
    tier="auto",                                          # "auto" | "review" | "manual"
    reason="mismo RFC y misma ciudad",                    # str (del LLM)
    candidates_seen=[                                     # list[dict] — auditoría completa
        {"id": "prod_482", "text": "acero_inoxidable, ...",  "score": 0.87},
        {"id": "prod_105", "text": "aluminio, perfil, ...",  "score": 0.76},
        ...  # 15 dicts
    ],
)
```

Cubre:
- Identidad del query
- Identidad del match elegido (o None si NINGUNO)
- Métricas del LLM (`confidence`, `reason`)
- Decisión de calibración (`tier`)
- Auditoría completa (`candidates_seen`) para revisar por qué el LLM eligió ese y no otro

---

## Q&A: `test_paper_scenario.py` — estructura y evaluación

### 21. ¿Qué hace `test_paper_scenario.py`? ¿Solo compara?

No. El archivo completo (`run()`) hace 3 cosas:

1. **Preparación offline** (`preparacion_index_candidates`) — indexa los 10 candidatos LinkedIn en FAISS
2. **Matching por cada query** (`match_one`) — ejecuta el pipeline ESRC completo (Extract → Search → Reason → Calibrate) para cada uno de los 5 queries
3. **Estadísticas** — calcula recall, precision, falsos positivos, abstenciones y muestra el top-3 de FAISS por query

La parte `expected = GROUND_TRUTH.get(qid)...` es solo la **evaluación** de cada match contra el ground truth para clasificarlo como CORRECTO / FALSO POS / ABSTENCIÓN. Pero antes de eso se ejecutó todo el pipeline real (con llamadas a Groq y Gemini).

### 22. ¿Se guarda el `status` (CORRECTO/FALSO POS/ABSTENCIÓN) en `results`?

No. `results.append(result)` guarda solo el `MatchResult` sin importar si acertó o no:

```python
for q in QUERY_SET:
    result = pipeline.match_one(q, qid, FIELD_MAP, use_llm_extract=True)
    # imprime CORRECTO/FALSO POS/ABSTENCIÓN en pantalla...
    results.append(result)   # ← guarda el MatchResult SÍ o SÍ
```

El `status` solo se imprime. Las estadísticas del final se recalculan de cero iterando `results` otra vez contra `GROUND_TRUTH`.

### 23. ¿`pipeline.stats(results)` vs los cálculos manuales (`correct`, `false_pos`, `abstentions`)? ¿Redundante?

No. Miden cosas **distintas**:

| `pipeline.stats(results)` | Cálculo manual |
|---|---|
| `auto` / `review` / `manual` | `correct` / `false_pos` / `abstentions` |
| ¿Qué tan **confiado** estaba el pipeline? | ¿**Acertó** o no? |
| Basado en `confidence` | Basado en `GROUND_TRUTH` |

Podrías tener un match `auto` (confianza 92%) que sea `false_pos`, o un match `manual` (confianza 30%) que sea `correct`. Son ejes independientes: uno mide la **calibración** (qué tan seguro se siente), el otro mide la **precisión real** (si le atinó).

Forma de `pipeline.stats(results)`:

```python
{
    "total": 5,
    "auto": 3, "auto_pct": 60.0,
    "review": 1, "review_pct": 20.0,
    "manual": 1, "manual_pct": 20.0,
    "avg_confidence": 0.782,
}
```

### 24. ¿Qué hacen `correct`, `false_pos` y `abstentions` exactamente?

Son **disjuntos** (no se solapan). Para un query en `GROUND_TRUTH`:

| `candidate_id` | Coincide con GT | Bucket |
|---|---|---|
| Sí | Sí | `correct` |
| Sí | No | `false_pos` |
| No | — | `abstentions` |

### 25. `sum(1 for r in results if ...)` — ¿cómo funciona?

Es un contador disfrazado. Por cada `r` que cumple las condiciones, genera un `1`, y `sum()` los suma:

```python
sum(1 for r in results if cond1 and cond2 and cond3)
#  ↑  ↑    ↑           ↑
#  │  │    │           └── filtra: solo los que pasan
#  │  │    └── itera sobre cada MatchResult
#  │  └── emite un 1 por cada r que pasa el filtro
#  └── suma todos los 1s → total que pasaron
```

Equivalente a:

```python
correct = 0
for r in results:
    if r.query_id in GROUND_TRUTH \
       and r.candidate_id \
       and str(r.candidate_id) == str(GROUND_TRUTH[r.query_id]):
        correct += 1
```

El `1` es solo un contador — no es el índice ni nada del `MatchResult`. Podría ser `True` o `999`, daría lo mismo.

### 26. TOP-3 CANDIDATOS POR QUERY (FAISS scores) — ¿qué hace?

Toma los 15 candidatos que FAISS devolvió para cada query, los **re-ordena** por score descendente (por si acaso), se queda con los **top 3**, y los imprime con su cosine similarity. Marca con `<-- CORRECTO` el que coincide con `GROUND_TRUTH`:

```python
seen = sorted(r.candidates_seen, key=lambda x: x.get("score", 0), reverse=True)[:3]
#         ↑ ya vienen ordenados de FAISS, pero re-ordena por si acaso
#                                                                     ↑ top 3

for c in seen:
    marker = " <-- CORRECTO" if str(c["id"]) == GROUND_TRUTH.get(r.query_id) else ""
    print(f"    {c['id']}  (score={c['score']:.4f}){marker}")
```

Es una **auditoría visual**: te dice si el candidato correcto estaba entre los top-3 de FAISS **antes** de que el LLM tomara su decisión. Si el correcto tiene score 0.23 y es el 9no, FAISS no lo vio venir — el LLM tendría que hacer magia para rescatarlo. Si tiene score 0.92 y es #1, FAISS le dejó la tarea fácil.

### 27. ¿Usa `test_paper_scenario.py` el método `match_batch()`?

No. Itera `match_one()` manualmente:

```python
for q in QUERY_SET:
    result = pipeline.match_one(q, qid, FIELD_MAP, use_llm_extract=True)
```

`match_batch()` es una función de conveniencia que hace exactamente lo mismo — iterar `match_one()` sobre una lista — solo que además imprime progreso cada 10 queries. En el test con solo 5 queries, un loop manual es más claro y permite intercalar la impresión del status y el ground truth entre queries.


```bash
docker compose build pipeline && docker compose run --rm pipeline python tests/test_paper_scenario.py
```