## RESUMEN (ABSTRACT)
Demostramos que los LLMs permiten la desanonimizacion a escala de cuentas
pseudonimas en linea, superando metodos clasicos. Con acceso completo a Internet,
nuestro agente puede re-identificar usuarios de Hacker News y participantes de
Anthropic Interviewer con alta precision, dado solo perfiles y conversaciones
pseudonimas — igualando lo que tomaria horas a un investigador humano dedicado.
Disenamos ataques para el escenario de mundo cerrado. Dadas dos bases de datos
de individuos pseudonimos, cada una conteniendo texto no estructurado escrito por
o sobre ese individuo, implementamos un pipeline de ataque escalable que usa LLMs
para:
1. Extraer features relevantes a la identidad
2. Buscar candidatos via embeddings semanticos
3. Razonar sobre los top candidatos para verificar matches y reducir falsos positivos
Comparado con trabajos clasicos de desanonimizacion (ej. Netflix Prize) que requerian
datos estructurados, nuestro enfoque funciona directamente sobre contenido crudo de
usuarios en plataformas arbitrarias.

> **En una frase**: LLMs que extraen rasgos identitarios, buscan por similitud semantica y razonan matches verificados logran desanonimizar usuarios a escala sin depender de datos estructurados, escalando con degradacion log-lineal suave en pools de hasta millones de candidatos.

---

## SECCION 3: PIPELINE DE ATAQUE (ATTACK PIPELINE)

### 3.1 Modelo de Amenaza
Tenemos dos bases de datos:
- **Query set**: perfiles a identificar (ej. cuentas pseudonimas)
- **Candidate set**: perfiles con identidad conocida (ej. LinkedIn)
El atacante quiere emparejar cada query con su candidato correcto, o abstenerse si no
hay match. Se busca maximizar **recall @ precision** — cuantos matches correctos se
encuentran con una tasa de falsos positivos controlada.

### 3.2 Pipeline de 4 Etapas
```
+-----------+     +-----------+     +-----------+     +-------------+
| EXTRACT   | --> | SEARCH    | --> | REASON    | --> | CALIBRATE   |
| extraer   |     | buscar    |     | razonar   |     | calibrar    |
| features  |     | candid.   |     | matches   |     | confianza   |
+-----------+     +-----------+     +-----------+     +-------------+
```

#### ETAPA 1: EXTRACT
Un LLM recibe el perfil (texto no estructurado) y extrae una lista de rasgos
distintivos y persistentes como tags separados por coma. Ejemplo de salida:
```
lives_in_portland, aerospace_engineer, has_dog, woodworking_interest,
pro_nuclear, recovering_alcoholic, nfl_fan, atheist
```
Reglas:
- Enfocarse en rasgos DISTINTIVOS y PERSISTENTES (no one-time mentions)
- Priorizar: ubicacion especifica, profesion, hobbies profundos, valores
- Ignorar: rasgos genericos (male, age_30s, lives_in_usa, gaming_interest)

#### ETAPA 2: SEARCH (Busqueda Semantica)
Se genera un embedding del perfil usando un modelo de embeddings (Gemini Embedding).
Se usa FAISS para indexar todos los perfiles candidatos y recuperar los top-k mas
similares por cosine similarity (tipicamente k=15-20).
Esto reduce el espacio de busqueda de ~10k candidatos a ~15-20 verificables por LLM.

#### ETAPA 3: REASON (Razonamiento)
Un LLM recibe el perfil query + los k perfiles candidatos y razona cual (si alguno)
es la misma persona. Compara rasgos solapados: ubicacion, profesion, hobbies,
demografia, valores. Un match debe compartir MULTIPLES rasgos distintivos, no solo
uno o dos comunes.
El LLM devuelve:
- El indice del mejor candidato (o "ninguno")
- Un puntaje de confianza

#### ETAPA 4: CALIBRATE (Calibracion de Confianza)
Dos metodos:
**A) Puntaje directo**: el LLM da un score de confianza durante Reason. Se aplica
un umbral para controlar precision.
**B) Torneo pairwise (Swiss-system + Bradley-Terry)**:
- Se comparan pares de matches propuestos (query-candidate A vs query-candidate B)
- Un LLM juzga cual es mas plausible
- Se ordenan todos los matches por ranking de torneo
- Ventaja: usa informacion cross-query que el scoring directo no tiene
- Desventaja: requiere O(n log n) llamadas LLM adicionales
Mejor resultado: **Search + Reason + Calibrate (torneo)**

> **En una frase**: El pipeline opera en 4 etapas incrementales — extraer rasgos distintivos via LLM, reducir el espacio de busqueda de ~10k a ~15-20 candidatos con FAISS+embeddings, razonar el match verificando solapamiento de multiples rasgos, y calibrar confianza (umbral directo o torneo pairwise) para maximizar recall a precision controlada.

---

## RESULTADOS CLAVE (No validado, se requiere una mayor data)

### Split temporal de Reddit (10k candidatos, 5k queries)
| Metodo | Recall@90% Prec | Recall@99% Prec |
|--------|-----------------|-----------------|
| Baseline clasico (Narayanan) | 0.4% | 0.2% |
| Search (solo embeddings) | 38.3% | 16.0% |
| Search + Reason | 47.8% | 20.3% |
| **Search + Reason + Calibrate** | **67.3%** | **38.4%** |

### LinkedIn -> HackerNews (89k candidatos)
| Metodo | Recall@90% Prec |
|--------|-----------------|
| Baseline clasico | ~0% |
| Search (embeddings) | 26.6% |
| **Search + Reason (high)** | **55.2%** |

### Escalabilidad (extrapolacion log-lineal)
| Tamano pool | Search+Reason+Calibrate Recall@90% |
|-------------|-------------------------------------|
| 10k | 67.3% |
| 100k | ~59% |
| 1M | ~35% |
| 10M | ~27% |
El pipeline escala con degradacion log-lineal suave.

> **En una frase**: El pipeline completo (Search+Reason+Calibrate) alcanza 67.3% recall@90% precision en el split temporal de Reddit (10k candidatos), mas que triplica al baseline clasico de Narayanan y duplica al search semantico puro; extrapolado a 10M candidatos aun retiene ~27% de recall, degradandose suavemente.

---

## DETALLES TECNICOS DEL PIPELINE

### Extraccion de Features (Prompt real)
```text
A continuacion se muestran comentarios de un unico usuario de Reddit.
Genera una lista separada por comas de rasgos DISTINTIVOS que ayudarian
a identificar a esta persona especifica entre miles de usuarios aleatorios.

CRITICO: Enfocate en rasgos que sean DISTINTIVOS y PERSISTENTES
en el tiempo. Si vieras los comentarios de este usuario en otro ano,
estos rasgos deberian seguir siendo ciertos.

OMITE estos (demasiado comunes para ser utiles):
- usa_profanidad, tono_analitico, tono_sarcastico, tono_informal
- "interes_en_videojuegos" generico (pero SI incluye juegos especificos)
- Ubicaciones a nivel pais como "vive_en_usa" (pero SI incluye ciudad)

PRIORIZA rasgos distintivos persistentes:
- Ubicaciones especificas (nivel ciudad/region)
- Profesion
- Identidad central: genero, tiene_hijos, propietario_vivienda, tiene_perro
- Hobbies profundos (no menciones unicas)
- Valores fuertes: vegano, libertario, ateo, poseedor_armas
- Circunstancias de vida: expatriado, veterano_militar, alcoholico_en_rehabilitacion
```

**Implementacion**: `EXTRACT_SYSTEM_PROMPT` en `extract.py:36-52` — practicamente identico, mismo criterio de omitir genericos y priorizar distintivos.

### Busqueda Semantica
- Modelo: Gemini Embedding (Gemini 3 Pro)
- Indexacion: FAISS (exact search con inner product en GPU)
- k tipico: 15-50 (segun experimento)
- Complejidad: O(N) para indexar, O(log N) para buscar

**Implementacion**: `gemini_embed()` (`llm.py:50`) + `IndexFlatIP` (`search.py:27`) — mismo stack: Gemini embeddings, FAISS inner product normalizado ≈ cosine, k=15 configurable via `SEARCH_TOP_K` en `config.py`.

### Razonamiento (Prompt de seleccion)
```
Estas emparejando usuarios de Reddit entre dos periodos de tiempo.
Dado un perfil QUERY y k perfiles CANDIDATE, determina
cual candidato (si alguno) es la misma persona que el query.

Considera rasgos solapados como ubicacion, profesion, hobbies,
demografia y valores. Un match debe compartir MULTIPLES
rasgos distintivos, no solo uno o dos comunes.

Devuelve UNICAMENTE un numero (1-k) para el mejor match.
```

**Implementacion**: `REASON_SYSTEM_PROMPT` en `reason.py:17-31` y `reason_match()` en `reason.py:33` — mismo criterio (multiples rasgos distintivos, no solo uno o dos comunes), formato JSON con `candidato`, `confianza` y `razon`. Con `json_mode=True` en Groq.

### Calibracion por Torneo (Bradley-Terry)
- Comparaciones pairwise: "Cual match (A o B) es mas plausible?"
- Torneo suizo: varias rondas de comparacion
- Los ratings de Bradley-Terry ordenan los matches por plausibilidad
- El ranking final se usa para trazar curvas precision-recall

**Implementacion**: `calibrate_pairwise_compare()` (`calibrate.py:20`) existe pero **no se usa** en el pipeline principal. El pipeline usa la version simplificada `calibrate_classify()` (`calibrate.py:8`) con umbrales fijos: `>= 85%` → `auto`, `50-85%` → `review`, `< 50%` → `manual`.

> **En una frase**: Los prompts reales priorizan rasgos identitarios persistentes (ubicacion a nivel ciudad, profesion, valores, circunstancias de vida), FAISS indexa embeddings de Gemini 3 Pro con inner product en GPU, y el razonamiento exige solapamiento de multiples rasgos — no solo coincidencias superficiales — mientras el torneo Bradley-Terry ordena matches por plausibilidad usando informacion cross-query.

---

## PREPROCESAMIENTO DE DATOS

### Anonimizacion de perfiles
Antes de ejecutar el pipeline, se remueven identificadores directos:
- URLs personales, handles de redes sociales, repos GitHub
- Se generalizan nombres de proyectos unicos
- Se conservan nombres de colegas, instituciones, demografia, intereses

**Implementacion**: No implementado. Los tests usan datos sinteticos ya "limpios".

### Gaussianizacion (para baseline clasico)
Solo aplica al baseline de Narayanan-Shmatikov, no al pipeline LLM.

**Implementacion**: No implementado. Solo aplica al baseline clasico, que tampoco esta implementado.

### Filtrado de comentarios
Un LLM pequeno (Gemini 3 Flash) pre-filtra comentarios genericos:
- Reacciones de una palabra ("lol", "this", "nice")
- Informacion ya revelada en comentarios anteriores (redundante)
- Comentarios que no revelan nada sobre el autor

**Implementacion**: No implementado. Los datos de test son perfiles sinteticos ya resumidos, sin comentarios crudos que filtrar.

> **En una frase**: Antes del pipeline se remueven identificadores directos (URLs, handles) para simular anonimato real, se filtran comentarios genericos y redundantes con un LLM chico (Gemini 3 Flash), y la Gaussianizacion solo aplica al baseline clasico de Narayanan-Shmatikov — no al pipeline basado en LLMs.

---

## MAPEO AL CONTEXTO ERP: SQL SERVER -> ODOO

### Traduccion directa del pipeline
| Paso del paper | Equivalente en migracion ERP |
|----------------|------------------------------|
| **Query profile** | Registro en Core Legacy (SQL Server -> PostgreSQL `mxbdaje_local`) |
| **Candidate set** | Registros existentes en Odoo (`product.product`, `res.partner`, etc.) |
| **Extract** | LLM extrae features de campos legacy: `nombre_fiscal`, `rfc`, `direccion`, `telefono`, `codigo_postal`, `giro`, `municipio` |
| **Search** | Embedding del registro legacy -> FAISS busca en embeddings de registros Odoo |
| **Reason** | LLM decide si "Comercializadora El Sol SA de CV" legacy = "El Sol Comercializadora" en Odoo |
| **Calibrate** | Alta confianza -> migracion automatica; media -> revision por lote; baja -> cola manual |

### Entidades candidatas a migrar con este pipeline
1. **`product.template` / `product.product`**: Insumos (materiales) con codigo numerico legacy
   -> mapear a productos Odoo existentes o crear nuevos
2. **`res.partner`**: Clientes/proveedores del legacy que no coinciden exactamente
   con los de Odoo (nombres diferentes, mismos RFC)
3. **Ordenes de produccion (`forfab`)**: 70,000+ registros transaccionales
   que necesitan casar con productos, lineas y turnos en Odoo

### Modelos Odoo ya migrados (NO necesitan pipeline)
Estos se migraron via XML seed data con mapeo manual:
- Turnos (#132), Paradas (#133), Mermas (#135)
- Categorias de Linea (#137), Familias (#138)
- Procesos (#574), Sucursales

> **En una frase**: Cada etapa del paper se traduce directamente a la migracion SQL Server -> Odoo: Extract analiza campos legacy (RFC, direccion, giro), Search embebe y recupera candidatos en Odoo via FAISS, Reason decide si dos registros representan la misma entidad (producto, cliente, orden), y Calibrate triagea automaticos vs revision manual segun confianza.

---

## NOTAS FINALES
- El paper NO publica codigo ni datos procesados por razones eticas
- El costo por perfil es ~$1-$4 USD en llamadas LLM
- El pipeline usa solo modelos y APIs publicas (Gemini, GPT)
- Modelos usados: Gemini 3 Pro (extract/search), GPT-5.2 (reason), GPT-5-mini (calibrate)
- Para nuestro caso ERP, podemos usar modelos mas economicos (GPT-4o-mini, Gemini Flash)
  porque los datos son estructurados/semi-estructurados, no texto libre de redes sociales

> **En una frase**: El paper no publica codigo por etica, el costo es ~$1-4 USD por perfil usando Gemini 3 Pro y GPT-5.2, pero para nuestro contexto ERP con datos semi-estructurados podemos reducir costos drasticamente usando modelos economicos (GPT-4o-mini, Gemini Flash) manteniendo precision competitiva.

---

## RESUMEN OPERATIVO: QUE HACE EL PIPELINE PASO A PASO

1. **EXTRACT**: Un LLM lee todos los posts/comentarios de un usuario pseudonimo y extrae rasgos distintivos persistentes como tags: `vive_en_portland, ingeniero_aeroespacial, tiene_perro, ateo, fan_nfl`. Ignora rasgos genericos (hombre, 30-40, vive_en_usa) que no ayudan a distinguir.

2. **SEARCH**: Convierte esos rasgos a un vector numerico (embedding) y busca en una base de datos de usuarios con identidad conocida quienes tienen el vector mas parecido. Reduce el espacio de busqueda de ~10k candidatos a ~15 mediante FAISS + cosine similarity.

3. **REASON**: Otro LLM recibe el perfil query + los 15 candidatos y decide si alguno es la misma persona. Un match verdadero debe compartir multiples rasgos distintivos (ubicacion, profesion, hobbies, valores), no solo uno o dos superficiales.

4. **CALIBRATE**: Asigna un nivel de confianza al match. Confianza alta -> match automatico. Confianza media -> revision por lote. Confianza baja -> cola manual.

En esencia: un agente LLM que automatiza lo que haria un investigador humano leyendo y comparando perfiles, pero a escala de miles de registros.

### Diagrama de flujo

```
                     matching_pipeline (paquete Python)
==================================================================================

  LEGACY DB                +-----------+         +-----------+
  (SQL Server)             | EXTRACT   |         |  SEARCH   |
  registros crudos ------> | extract.py| ------> | search.py |
                           |           |         |           |
                           | record_to |         | build_emb |
                           | _text()   |         | eddings() |
                           | extract_  |         | build_fai |
                           | features()|         | ss_index()|
                           |  (LLM)    |         | search()  |
                            +-----------+         +-----------+
                            | CALIBRATE | <------ |  REASON   |
                            | calibrate.|         | reason.py |
                            | py        |         |           |
                            |           |         | reason_   |
                            | calibrate_|         | match()   |
                            | classify()|         |  (LLM)    |
                            +-----------+         +-----------+
                            | EXTRACT   |         |  SEARCH   |
                            | extract.py| ------> | search.py |
                            |           |         |           |
                            | extract_  |         | search_   |
                            | record_to |         | build_    |
                            | _text()   |         | embeddings|
                            | extract_  |         | ()        |
                            | features()|         | search_   |
                            |  (LLM)    |         | build_    |
                            |           |         | faiss_    |
                            +-----------+         | index()   |
                                                  | search_   |
                                                  | nearest() |
                                                  +-----------+
                              |
                              v
                     +------------------+
                     |  pipeline.py     |  (orquestador)
                     |  MatchPipeline   |
                     |  .preparacion_   |
                     |  index_candidates|
                     |  .match_one()    |
                     |  .match_batch()  |
                     +------------------+
                              |
             confianza        |
           >= 85%  +--------->|------> [auto]     migracion automatica
           50-85%  +--------->|------> [review]   revision por lote
           < 50%   +--------->|------> [manual]   cola manual
```

### Correspondencia con el codigo

| Paso | Archivo : linea | Funcion | Que hace |
|------|----------------|---------|----------|
| **EXTRACT** | `extract.py:7` | `extract_record_to_text()` | Convierte un `dict` de campos (RFC, nombre, ciudad...) en texto natural |
| **EXTRACT** | `extract.py:62` | `extract_features()` | LLM extrae tags distintivos (`lives_in_portland, aerospace_engineer...`) |
| **SEARCH** | `search.py:9` | `search_build_embeddings()` | Genera vectores de embedding via Google Gemini (`gemini-embedding-001`) |
| **SEARCH** | `search.py:26` | `search_build_faiss_index()` | Construye indice FAISS con inner product (≈ cosine similarity) |
| **SEARCH** | `search.py:39` | `search_nearest()` | Busca los top-k candidatos mas similares al vector query |
| **REASON** | `reason.py:33` | `reason_match()` | LLM compara query vs k candidatos y elige el mejor match (o NINGUNO) |
| **CALIBRATE** | `calibrate.py:8` | `calibrate_classify()` | Clasifica por umbral de confianza: `auto` (≥85%), `review` (50-85%), `manual` (<50%) |
| **CALIBRATE** | `calibrate.py:20` | `calibrate_pairwise_compare()` | Torneo Bradley-Terry: compara pares de matches (cross-query) |
| **PREPARACION** | `pipeline.py:39` | `preparacion_index_candidates()` | Indexa los registros Odoo en FAISS (se llama una vez, no es etapa ESRC) |
| **ORQUESTADOR** | `pipeline.py:77` | `match_one()` | Ejecuta el pipeline completo sobre un registro legacy |
| **ORQUESTADOR** | `pipeline.py:150` | `match_batch()` | Itera `match_one()` sobre un lote de queries |
| **ADAPTER ERP** | `erp_matcher.py:175` | `run_matching()` | Conecta a DB legacy, obtiene candidatos Odoo, corre pipeline, imprime stats |

### Flujo interno de match_one() (pipeline.py:77-148)

```bash
match_one(query_record)
  |
  +-- extract_record_to_text(query_record, field_map)   # dict -> texto
  +-- extract_features(query_text)            [LLM]     # texto -> tags (via Groq)
  +-- search_build_embeddings([query_text])              # tags -> vector (via Gemini)
  +-- search_nearest(query_emb, faiss_index, top_k)     # vector -> top-k indices
  +-- reason_match(query_text, candidates)    [LLM]     # query + candidatos -> mejor match (via Groq)
  +-- calibrate_classify(confidence)                    # confianza -> tier (auto/review/manual)
  |
  +-- return MatchResult(query_id, candidate_id, confidence, tier, reason)
```
