# Traducción: Large-scale online deanonymization with LLMs
### arXiv:2602.16800 — Lermen, Paleka et al., 2026

---

## RESUMEN (ABSTRACT)

Demostramos que los LLMs permiten la desanonimización a escala de cuentas
pseudónimas en línea, superando métodos clásicos. Con acceso completo a Internet,
nuestro agente puede re-identificar usuarios de Hacker News y participantes de
Anthropic Interviewer con alta precisión, dado solo perfiles y conversaciones
pseudónimas — igualando lo que tomaría horas a un investigador humano dedicado.

Diseñamos ataques para el escenario de mundo cerrado. Dadas dos bases de datos
de individuos pseudónimos, cada una conteniendo texto no estructurado escrito por
o sobre ese individuo, implementamos un pipeline de ataque escalable que usa LLMs
para:
1. Extraer features relevantes a la identidad
2. Buscar candidatos vía embeddings semánticos
3. Razonar sobre los top candidatos para verificar matches y reducir falsos positivos

Comparado con trabajos clásicos de desanonimización (ej. Netflix Prize) que requerían
datos estructurados, nuestro enfoque funciona directamente sobre contenido crudo de
usuarios en plataformas arbitrarias.

---

## SECCIÓN 3: PIPELINE DE ATAQUE (ATTACK PIPELINE)

### 3.1 Modelo de Amenaza

Tenemos dos bases de datos:
- **Query set**: perfiles a identificar (ej. cuentas pseudónimas)
- **Candidate set**: perfiles con identidad conocida (ej. LinkedIn)

El atacante quiere emparejar cada query con su candidato correcto, o abstenerse si no
hay match. Se busca maximizar **recall @ precision** — cuántos matches correctos se
encuentran con una tasa de falsos positivos controlada.

### 3.2 Pipeline de 4 Etapas

```
┌─────────┐     ┌─────────┐     ┌─────────┐     ┌───────────┐
│ EXTRACT │ ──▶ │ SEARCH  │ ──▶ │ REASON  │ ──▶ │ CALIBRATE │
│ extraer │     │ buscar  │     │ razonar │     │ calibrar   │
│ features│     │ candid. │     │ matches │     │ confianza  │
└─────────┘     └─────────┘     └─────────┘     └───────────┘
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
- Priorizar: ubicación específica, profesión, hobbies profundos, valores
- Ignorar: rasgos genéricos (male, age_30s, lives_in_usa, gaming_interest)

#### ETAPA 2: SEARCH (Búsqueda Semántica)
Se genera un embedding del perfil usando un modelo de embeddings (Gemini Embedding).
Se usa FAISS para indexar todos los perfiles candidatos y recuperar los top-k más
similares por cosine similarity (típicamente k=15-20).

Esto reduce el espacio de búsqueda de ~10k candidatos a ~15-20 verificables por LLM.

#### ETAPA 3: REASON (Razonamiento)
Un LLM recibe el perfil query + los k perfiles candidatos y razona cuál (si alguno)
es la misma persona. Compara rasgos solapados: ubicación, profesión, hobbies,
demografía, valores. Un match debe compartir MÚLTIPLES rasgos distintivos, no solo
uno o dos comunes.

El LLM devuelve:
- El índice del mejor candidato (o "ninguno")
- Un puntaje de confianza

#### ETAPA 4: CALIBRATE (Calibración de Confianza)
Dos métodos:

**A) Puntaje directo**: el LLM da un score de confianza durante Reason. Se aplica
un umbral para controlar precision.

**B) Torneo pairwise (Swiss-system + Bradley-Terry)**:
- Se comparan pares de matches propuestos (query-candidate A vs query-candidate B)
- Un LLM juzga cuál es más plausible
- Se ordenan todos los matches por ranking de torneo
- Ventaja: usa información cross-query que el scoring directo no tiene
- Desventaja: requiere O(n log n) llamadas LLM adicionales

Mejor resultado: **Search + Reason + Calibrate (torneo)**

---

## RESULTADOS CLAVE

### Split temporal de Reddit (10k candidatos, 5k queries)

| Método | Recall@90% Prec | Recall@99% Prec |
|--------|-----------------|-----------------|
| Baseline clásico (Narayanan) | 0.4% | 0.2% |
| Search (solo embeddings) | 38.3% | 16.0% |
| Search + Reason | 47.8% | 20.3% |
| **Search + Reason + Calibrate** | **67.3%** | **38.4%** |

### LinkedIn → HackerNews (89k candidatos)

| Método | Recall@90% Prec |
|--------|-----------------|
| Baseline clásico | ~0% |
| Search (embeddings) | 26.6% |
| **Search + Reason (high)** | **55.2%** |

### Escalabilidad (extrapolación log-lineal)

| Tamaño pool | Search+Reason+Calibrate Recall@90% |
|-------------|-------------------------------------|
| 10k | 67.3% |
| 100k | ~59% |
| 1M | ~35% |
| 10M | ~27% |

El pipeline escala con degradación log-lineal suave.

---

## DETALLES TÉCNICOS DEL PIPELINE

### Extracción de Features (Prompt real)

```
Below are comments from a single Reddit user.
Output a comma-separated list of DISTINCTIVE traits that would help
identify this specific person among thousands of random Reddit users.

CRITICAL: Focus on traits that are BOTH distinctive AND persistent
over time. If you saw this user's comments from a different year,
these traits should still be true.

SKIP these (too common to be useful):
- uses_profanity, analytical_tone, sarcastic_tone, informal_tone
- Generic "gaming_interest" (but DO include specific games)
- Country-level locations like "lives_in_usa" (but DO include city)

PRIORITIZE distinctive persistent traits:
- Specific locations (city/region level)
- Profession field
- Core identity: gender, has_children, homeowner, has_dog
- Deep hobbies (not one-off mentions)
- Strong values: vegan, libertarian, atheist, gun_owner
- Life circumstances: expat, military_veteran, recovering_alcoholic
```

### Búsqueda Semántica

- Modelo: Gemini Embedding (Gemini 3 Pro)
- Indexación: FAISS (exact search con inner product en GPU)
- k típico: 15-50 (según experimento)
- Complejidad: O(N) para indexar, O(log N) para buscar

### Razonamiento (Prompt de selección)

```
You are matching Reddit users across two time periods.
Given a QUERY user profile and k CANDIDATE profiles, determine
which candidate (if any) is the same person as the query.

Consider overlapping traits like location, profession, hobbies,
demographics, and values. A match should share MULTIPLE
distinctive traits, not just one or two common ones.

Output ONLY a single number (1-k) for the best match.
```

### Calibración por Torneo (Bradley-Terry)

- Comparaciones pairwise: "¿Cuál match (A o B) es más plausible?"
- Torneo suizo: varias rondas de comparación
- Los ratings de Bradley-Terry ordenan los matches por plausibilidad
- El ranking final se usa para trazar curvas precision-recall

---

## PREPROCESAMIENTO DE DATOS

### Anonimización de perfiles

Antes de ejecutar el pipeline, se remueven identificadores directos:
- URLs personales, handles de redes sociales, repos GitHub
- Se generalizan nombres de proyectos únicos
- Se conservan nombres de colegas, instituciones, demografía, intereses

### Gaussianización (para baseline clásico)

Solo aplica al baseline de Narayanan-Shmatikov, no al pipeline LLM.

### Filtrado de comentarios

Un LLM pequeño (Gemini 3 Flash) pre-filtra comentarios genéricos:
- Reacciones de una palabra ("lol", "this", "nice")
- Información ya revelada en comentarios anteriores (redundante)
- Comentarios que no revelan nada sobre el autor

---

## MAPEO AL CONTEXTO ERP: SQL SERVER → ODOO

### Traducción directa del pipeline

| Paso del paper | Equivalente en migración ERP |
|----------------|------------------------------|
| **Query profile** | Registro en Core Legacy (SQL Server → PostgreSQL `mxbdaje_local`) |
| **Candidate set** | Registros existentes en Odoo (`product.product`, `res.partner`, etc.) |
| **Extract** | LLM extrae features de campos legacy: `nombre_fiscal`, `rfc`, `direccion`, `telefono`, `codigo_postal`, `giro`, `municipio` |
| **Search** | Embedding del registro legacy → FAISS busca en embeddings de registros Odoo |
| **Reason** | LLM decide si "Comercializadora El Sol SA de CV" legacy = "El Sol Comercializadora" en Odoo |
| **Calibrate** | Alta confianza → migración automática; media → revisión por lote; baja → cola manual |

### Entidades candidatas a migrar con este pipeline

1. **`product.template` / `product.product`**: Insumos (materiales) con código numérico legacy
   → mapear a productos Odoo existentes o crear nuevos

2. **`res.partner`**: Clientes/proveedores del legacy que no coinciden exactamente
   con los de Odoo (nombres diferentes, mismos RFC)

3. **Órdenes de producción (`forfab`)**: 70,000+ registros transaccionales
   que necesitan casar con productos, líneas y turnos en Odoo

### Modelos Odoo ya migrados (NO necesitan pipeline)

Estos se migraron vía XML seed data con mapeo manual:
- Turnos (#132), Paradas (#133), Mermas (#135)
- Categorías de Línea (#137), Familias (#138)
- Procesos (#574), Sucursales

---

## NOTAS FINALES

- El paper NO publica código ni datos procesados por razones éticas
- El costo por perfil es ~$1-$4 USD en llamadas LLM
- El pipeline usa solo modelos y APIs públicas (Gemini, GPT)
- Modelos usados: Gemini 3 Pro (extract/search), GPT-5.2 (reason), GPT-5-mini (calibrate)
- Para nuestro caso ERP, podemos usar modelos más económicos (GPT-4o-mini, Gemini Flash)
  porque los datos son estructurados/semi-estructurados, no texto libre de redes sociales
