# Historial de agente — 2026-05-20

Sesión de puesta a punto del pipeline ESRC (`matching_pipeline`).

---

## Diagnóstico inicial

### Contexto cargado
Proyecto `matching_pipeline/` — implementa el pipeline Extract→Search→Reason→Calibrate
basado en arXiv:2602.16800, adaptado para migración ERP (Big Magic legacy → Odoo 19).
Modelos: chat via Groq (gratuito), embeddings via Gemini (gratuito).

### Problemas encontrados de entrada (3 archivos desactualizados)

| # | Archivo | Problema | Causa |
|---|---------|----------|-------|
| 1 | `Dockerfile:13` | CMD importa `embed_client` — no existe en `llm.py` | Código src/ se migró de Ollama a Groq+Gemini pero el Dockerfile quedó viejo |
| 2 | `tests/test_dry_run.py:141-148` | Exige `OLLAMA_HOST` — pero el pipeline ya no usa Ollama | Mismo motivo: se cambió el stack pero el test no se actualizó |
| 3 | `resumen_pipeline.md:293,306-316` | Tabla dice "OpenAI text-embedding-3-small" y funciones con parámetro `client` inexistente | Documentación desfasada del código real |

---

## Correcciones aplicadas

### 1. Dockerfile (`Dockerfile:13`)
```diff
- CMD ["python", "-c", "from matching_pipeline.llm import chat_client, embed_client;
-      print('Pipeline listo (Groq + Ollama)')"]
+ CMD ["python", "-c", "from matching_pipeline.llm import chat_client, chat, embed;
+      print('Pipeline listo (Groq + Gemini)')"]
```
**Razón:** `embed_client` no existe. Existen `chat_client`, `chat()`, `embed()`.

### 2. test_dry_run.py (`tests/test_dry_run.py:139-148`)
```diff
- ollama_host = os.environ.get("OLLAMA_HOST", "")
- if not ollama_host:
-     print("Configura OLLAMA_HOST en .env ...")
+ gemini_key = os.environ.get("GEMINI_API_KEY", "")
+ if not gemini_key:
+     print("Configura GEMINI_API_KEY en .env ...")
```
**Razón:** El pipeline usa Groq + Gemini, no Ollama.

### 3. resumen_pipeline.md — tabla de correspondencia
```diff
- | SEARCH | search.py:9 | build_embeddings() | ...via OpenAI (text-embedding-3-small) |
+ | SEARCH | search.py:9 | build_embeddings() | ...via Google Gemini (gemini-embedding-001) |
```
```diff
- +-- extract_features(query_text, client)    [LLM]
- +-- build_embeddings([query_text], client)
- +-- reason_match(query_text, candidates, client) [LLM]
+ +-- extract_features(query_text)            [LLM]     # texto -> tags (via Groq)
+ +-- build_embeddings([query_text])                     # tags -> vector (via Gemini)
+ +-- reason_match(query_text, candidates)    [LLM]     # query + candidatos -> mejor match (via Groq)
```
**Razón:** Las funciones reales no reciben `client` como parámetro (lo importan internamente de `.llm`).

### 4. .env creado desde .env.example
```bash
cp .env.example .env
```
**Razón:** `docker-compose.yml` referencia `env_file: - .env`, no `.env.example`.

---

## Migración de SDK de embeddings (3 archivos + 1 nuevo test)

### El problema
Al ejecutar `test_paper_scenario.py`, el pipeline falló en `build_embeddings()`:

```
NotFound: 404 models/text-embedding-004 is not found for API version v1beta
```

### Diagnóstico (NO adivinación)

Se creó `tests/list_models.py` que ejecuta `client.models.list()` — exactamente lo
que el error sugería. Resultado:

```
Modelos de embedding disponibles:
  models/gemini-embedding-001       ← 3072 dims
  models/gemini-embedding-2
  models/gemini-embedding-2-preview
```

`text-embedding-004` simplemente **no existe** en la API key gratuita.

Se creó `tests/test_embed.py` que probó `gemini-embedding-001` → OK, 3072 dimensiones.

### Corrección aplicada

| Archivo | Antes | Después | Motivo |
|---------|-------|---------|--------|
| `requirements.txt:6` | `google-generativeai>=0.8` | `google-genai>=1.0` | SDK deprecado → SDK oficial actual |
| `llm.py:37-56` | `import google.generativeai` + `genai.embed_content()` uno por texto | `from google import genai` + `client.models.embed_content()` batch | API del nuevo SDK, soporta lote nativo |
| `llm.py:40` | `models/text-embedding-004` | `gemini-embedding-001` | El que existe en la API |
| `.env:9` | `models/text-embedding-004` | `gemini-embedding-001` | Coherencia con llm.py |
| `.env.example:9` | `models/text-embedding-004` | `gemini-embedding-001` | Coherencia |

---

## Nuevos archivos creados

| Archivo | Propósito |
|---------|-----------|
| `tests/test_paper_scenario.py` | Test fiel al paper: 5 perfiles pseudónimos (Reddit) + 10 perfiles reales (LinkedIn), pipeline ESRC completo con ground truth |
| `tests/list_models.py` | Lista modelos disponibles en Gemini via `client.models.list()` |
| `tests/test_embed.py` | Prueba directa de embedding con modelo candidato |
| `historial_agente/historial_2026-05-20.md` | Este archivo |

---

## Notas sobre Docker

- **Volúmenes montados:** solo `./src:/app/src` — cambios en `src/` no requieren rebuild
- **No montados:** `tests/` y `requirements.txt` se copian en `docker build` — sí requieren rebuild
- `.env` se carga via `env_file: - .env` en docker-compose — no requiere rebuild

---

## Estado final — listo para probar

```bash
docker compose run --rm pipeline python tests/test_paper_scenario.py
```

Stack confirmado:
- **Chat:** Groq (`llama-3.3-70b-versatile`)
- **Embeddings:** Gemini (`gemini-embedding-001`, 3072 dims)
- **Búsqueda:** FAISS (inner product)
- **SDK embeddings:** `google-genai` (oficial, mantenido)

---

## Separación de prompts: ERP vs Paper

### El problema
`extract.py` y `reason.py` tenían prompts únicos, duros, orientados a ERP. Al ejecutar
`test_paper_scenario.py` (perfiles de Reddit/LinkedIn), el LLM extraía tags pobres
porque el prompt priorizaba RFC, razón social, etc. — campos que no existen en un perfil de usuario.

### Solución: patrón `_AJE` + `_PROMPT` genérico

Cada script de etapa expone dos prompts:

| Script | Prompt AJE (ERP) | Prompt genérico (Paper) |
|--------|-----------------|------------------------|
| `extract.py` | `EXTRACT_SYSTEM_PROMPT_AJE` — RFC, razón social, giro | `EXTRACT_SYSTEM_PROMPT` — profesión, ciudad, hobbies, valores |
| `reason.py` | `REASON_SYSTEM_PROMPT_AJE` — RFC/NIT idéntico, nombre similar | `REASON_SYSTEM_PROMPT` — ubicación, profesión, hobbies concurrentes |

Las funciones `extract_features()` y `reason_match()` usan el prompt genérico por defecto.
Para ERP hay que switchear manualmente a `_AJE`.

### Groq + json_mode: palabra "json" obligatoria

Groq exige que el prompt contenga la palabra literal `json` (minúscula) cuando se usa
`response_format: json_object`. Los prompts originales usaban `JSON` (mayúsculas) y Groq
lo rechazaba. Se cambió `"Responde en formato JSON:"` → `"Responde en formato json:"`.

---

## Convención de nombres: prefijo de etapa

### Regla
Toda función pública debe llevar como prefijo el nombre de su etapa
(`extract_`, `search_`, `reason_`, `calibrate_`) para que el lector
sepa de qué etapa proviene sin necesidad de ver el `import`.

### Renombres aplicados

| Script | Antes | Después |
|--------|-------|---------|
| `extract.py` | `record_to_text()` | `extract_record_to_text()` |
| | `extract_features()` | *(ya tenía prefijo, no se tocó)* |
| `search.py` | `build_embeddings()` | `search_build_embeddings()` |
| | `build_faiss_index()` | `search_build_faiss_index()` |
| | `search()` | `search_nearest()` |
| `reason.py` | `reason_match()` | *(ya tenía prefijo, no se tocó)* |
| `calibrate.py` | `classify()` | `calibrate_classify()` |
| | `pairwise_compare()` | `calibrate_pairwise_compare()` |

Actualizados: definiciones + imports + llamadas en `pipeline.py` + tabla y diagrama en `resumen_pipeline.md`.

### Funciones de `llm.py`: origen del modelo explícito

En cada etapa, `chat(...)` y `embed(...)` no revelaban qué modelo se usaba.
Había que saltar a `llm.py` para saberlo.

| Antes | Después | Modelo |
|-------|---------|--------|
| `chat()` | `groq_chat()` | Groq (`llama-3.3-70b-versatile`) |
| `embed()` | `gemini_embed()` | Gemini (`gemini-embedding-001`) |

Actualizados: `llm.py`, `extract.py`, `search.py`, `reason.py`, `calibrate.py`, `Dockerfile`.

---

## Resultado: test_paper_scenario.py funciona

```
Recall:  80%  (4/5 matches correctos)
Precision: 100% (0 falsos positivos)
Abstenciones: 1 (reddit_user_02 — falló en EXTRACT, no en REASON)
Auto (>=85%):  3   (60%)
Review (50-85%): 1 (20%)
Manual (<50%):   1 (20%)
```

El único fallo fue `reddit_user_02` — el EXTRACT con prompt ERP extrajo tags pobres
(ya corregido con el prompt de Paper). FAISS lo rankeó #1, pero REASON no encontró
suficientes rasgos solapados en los tags mal extraídos.

---

## Stack final

| Componente | Modelo/Herramienta |
|-----------|-------------------|
| Chat | Groq — `llama-3.3-70b-versatile` |
| Embeddings | Gemini — `gemini-embedding-001` (3072 dims) |
| SDK embeddings | `google-genai>=1.0` |
| Búsqueda | FAISS `IndexFlatIP` |
| Orquestador | `MatchPipeline` (EXTRACT → SEARCH → REASON → CALIBRATE) |

---

## Archivos modificados (resumen)

| Archivo | Cambios |
|---------|---------|
| `Dockerfile` | CMD corregido (quitar `embed_client`, renombrar `chat`/`embed`) |
| `requirements.txt` | `google-generativeai` → `google-genai` |
| `.env` | Creado desde `.env.example`, modelo embedding corregido |
| `.env.example` | Modelo embedding corregido |
| `src/matching_pipeline/llm.py` | SDK nuevo, `groq_chat()`/`gemini_embed()`, modelo `gemini-embedding-001` |
| `src/matching_pipeline/extract.py` | `EXTRACT_SYSTEM_PROMPT_AJE` + `EXTRACT_SYSTEM_PROMPT`, `extract_record_to_text()`, `groq_chat()` |
| `src/matching_pipeline/search.py` | `search_build_embeddings()`, `search_build_faiss_index()`, `search_nearest()`, `gemini_embed()` |
| `src/matching_pipeline/reason.py` | `REASON_SYSTEM_PROMPT_AJE` + `REASON_SYSTEM_PROMPT` (con "json" minúscula), `groq_chat()` |
| `src/matching_pipeline/calibrate.py` | `calibrate_classify()`, `calibrate_pairwise_compare()`, `groq_chat()` |
| `src/matching_pipeline/pipeline.py` | Imports y llamadas renombrados |
| `resumen_pipeline.md` | Tabla, diagrama, flujo match_one actualizados |
| `tests/test_dry_run.py` | `OLLAMA_HOST` → `GEMINI_API_KEY` |

## Archivos nuevos

| Archivo | Propósito |
|---------|-----------|
| `tests/test_paper_scenario.py` | Test fiel al paper: 5 queries Reddit + 10 candidatos LinkedIn, ground truth |
| `tests/list_models.py` | Lista modelos Gemini disponibles |
| `tests/test_embed.py` | Prueba directa de embedding |
| `PROJECT_NOTES.md` | Resumen de conceptos clave del pipeline |

---

## Entendiendo el flujo: preparación vs etapas ESRC

### `preparacion_index_candidates()` NO es una etapa — es setup offline

Se llama **una sola vez** antes de cualquier match. Reusa funciones de extract/search
por practicidad, pero no es parte del pipeline ESRC:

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
```

Guarda 4 atributos en el pipeline:

```python
self._candidate_texts: list[str]          # ["aerospace_engineer, portland, ...", ...]
self._candidate_ids: list[str]            # ["linkedin_101", "linkedin_102", ...]
self._candidate_embeddings: np.ndarray    # shape (N, 3072)
self._faiss_index: faiss.IndexFlatIP      # N vectores normalizados, 3072 dims
```

### Las 4 etapas ESRC solo ocurren en `match_one()`

```
              match_one()  (por CADA query)
              ==============================
QUERY_PROFILE
    │
    ├── EXTRACT:   extract_record_to_text() + extract_features()  [Groq]
    ├── SEARCH:    search_build_embeddings() + search_nearest()   [Gemini + FAISS]
    ├── REASON:    reason_match()                                 [Groq]
    └── CALIBRATE: calibrate_classify()
    │
    └── return MatchResult
```

---

## Cómo funciona `extract_record_to_text()` con `FIELD_MAP`

`FIELD_MAP` **controla qué campos se extraen y con qué etiqueta**.
No es decorativo — es un filtro + etiquetador:

```python
r = {
    "id": "linkedin_101",        # ← IGNORADO (no está en FIELD_MAP)
    "texto": "Aerospace Engineer at Boeing...",
}

FIELD_MAP = {"texto": "Perfil"}
```

La iteración va sobre las **claves de FIELD_MAP**, no sobre las de `r`:

```python
for field, label in field_map.items():
    # field="texto"  →  r.get("texto")  →  "Aerospace Engineer..."
    # label="Perfil" →  "Perfil: Aerospace Engineer..."
    value = r.get(field)
    lines.append(f"{label}: {value}")
```

Dos funciones de `FIELD_MAP`:
1. **Filtro**: si `r` tiene 20 campos y `FIELD_MAP` solo 3, solo salen esos 3
2. **Etiqueta**: `"texto"` → `"Perfil"` le da contexto semántico al LLM

En ERP la utilidad es más visible — `FIELD_MAP` denso con `"razon_social"→"Razon Social"`,
`"rfc"→"RFC"`, etc. En el paper es más simple (`{"texto":"Perfil"}`) porque los datos
ya vienen como texto libre.

---

## Cómo se llenan `_candidate_texts` e `_candidate_ids`

Por cada registro candidato se guardan dos valores en arrays paralelos:

```python
# r = {"id": "linkedin_101", "texto": "Aerospace Engineer at Boeing..."}

tags = extract_features("Perfil: Aerospace Engineer at Boeing...")
# → ["aerospace_engineer", "boeing", "portland_oregon", "wing_design", "dog_owner"]

text = ", ".join(tags)
# → "aerospace_engineer, boeing, portland_oregon, wing_design, dog_owner"

self._candidate_texts.append(text)

self._candidate_ids.append(str(r.get(id_field, "")))
# id_field = "id"  →  "linkedin_101"
```

Resultado — arrays alineados por índice:

| `_candidate_ids[i]` | `_candidate_texts[i]` |
|---------------------|----------------------|
| `"linkedin_101"` | `"aerospace_engineer, boeing, portland_oregon, ..."` |
| `"linkedin_102"` | `"software_engineer, austin_texas, go_rust, rock_climbing, ..."` |

- `_candidate_texts[i]` → se embebe con Gemini y se envía a REASON como texto del candidato
- `_candidate_ids[i]` → se devuelve en `MatchResult.candidate_id` si hay match

El ID original nunca se modifica — solo se conserva para identificación final.

---

## `extract_features()` por dentro — tokenización y predicción

### Qué se envía a Groq

```python
response = groq_chat(
    messages=[
        {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
        {"role": "user", "content": f"Registro:\n{record_text}"},
    ],
    temperature=0.1,
    max_tokens=200,
)
```

### Serialización y tokenización (llama-3.3, BPE, ~128k vocab)

```
<|system|>          → [128006]
Eres                → [14219]           (1 token — palabra frecuente)
asistente           → [8582, 1606, 234] (3 tokens — no está en el vocab)
Aerospace           → [78042]           (1 token — nombre propio)
_Boeing             → [374, 88901]      (2 tokens)
```

Resultado: ~200-300 tokens de entrada.

### Predicción: dos fases (Prefill + Decode)

**Fase 1 — Prefill:** el perfil completo se procesa de golpe. Self-attention permite que cada token mire a todos los demás en paralelo ("boeing" se relaciona con "aerospace", "Portland", etc).

**Fase 2 — Decode:** generación token por token, condicionada en el perfil completo + lo ya generado:

```
t=1:  contexto_completo                              →  P(vocab)  →  argmax  →  "a"        [264]
t=2:  contexto_completo + [264]                      →  P(vocab)  →  argmax  →  "erospace" [45678]
...
t=N:  contexto_completo + [264, ..., último_token]   →  P(vocab)  →  argmax  →  <|eot|>   [128009]
```

El modelo no "selecciona" rasgos — genera todo el texto completo (sustantivos, comas, espacios). La selección de rasgos relevantes la guía el prompt. El split por coma en Python convierte la respuesta en lista de tags.

---

## Revisión del flujo: EXTRACT → SEARCH en orden

Sesión de profundización en `PROJECT_NOTES.md`, recorriendo cada bloque en el orden
real del pipeline (EXTRACT primero, SEARCH después).

### Completados comentarios en `search.py`

```python
for i in range(0, len(_candidate_text), batch_size):    #i=0:    batch = _candidate_text[0:100]
    batch = _candidate_text[i : i + batch_size]         #i=100:  batch = _candidate_text[100:200]
                                                        #i=200:  batch = _candidate_text[200:250]
    embeddings.extend(gemini_embed(batch))
```

Agregado el caso `i=200` (último lote de 50 perfiles con 250 candidatos).

### Actualizado `PROJECT_NOTES.md`

1. **Tabla de 3 arrays paralelos** — agregada columna `_candidate_embeddings[i][:3]` con valores ejemplo, dejando claro que los tres arrays (`_candidate_ids`, `_candidate_texts`, `_candidate_embeddings`) son paralelos y comparten el mismo índice.

2. **`search_build_embeddings()` — procesamiento por lotes** — nueva sección al final del archivo explicando:
   - 3 lotes con `batch_size=100` para 250 candidatos
   - `gemini_embed()` devuelve `list[list[float]]`, `extend` aplana, `np.array` convierte a `(N, 3072)`
   - El resultado es `self._candidate_embeddings` que alimenta FAISS

### Orden del documento

`PROJECT_NOTES.md` sigue el flujo real del pipeline:
1. Atributos del pipeline (setup)
2. EXTRACT — `extract_record_to_text()` + `FIELD_MAP`
3. EXTRACT — `extract_features()` por dentro (Groq, tokenización, Prefill+Decode)
4. SEARCH — Gemini Embedding no es LLM (comparación Encoder vs Decoder)
5. SEARCH — `search_build_embeddings()` procesamiento por lotes (al final)
