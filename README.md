## Large-scale online deanonymization with LLMs
### arXiv:2602.16800 — Lermen, Paleka et al., 2026

---

### RESUMEN (ABSTRACT)

Demostramos que los modelos de lenguaje grandes (LLMs) pueden realizar
desanonimizacion a escala de cuentas pseudonimas en linea, superando metodos
clasicos. Con acceso completo a Internet, nuestro agente puede re-identificar
usuarios de Hacker News y participantes de Anthropic Interviewer con alta precision,
dado solo perfiles y conversaciones pseudonimas, igualando lo que tomaria horas
a un investigador humano dedicado. Luego disenamos ataques para el escenario de
mundo cerrado. Dadas dos bases de datos de individuos pseudonimos, cada una con
texto no estructurado escrito por o sobre ese individuo, implementamos un pipeline
de ataque escalable que usa LLMs para: (1) extraer caracteristicas relevantes a la
identidad, (2) buscar candidatos mediante embeddings semanticos, y (3) razonar
sobre los mejores candidatos para verificar coincidencias y reducir falsos positivos.
Frente a trabajos clasicos de desanonimizacion (ej. Netflix Prize) que requerian
datos estructurados, nuestro enfoque funciona directamente sobre contenido crudo
de usuarios en plataformas arbitrarias. Construimos tres datasets con ground truth
conocido para evaluar nuestros ataques. En cada escenario, los metodos basados en
LLM superan sustancialmente las lineas base clasicas, alcanzando hasta 68% de
recall al 90% de precision, comparado con cerca de 0% para el mejor metodo no-LLM.

---

### 1. INTRODUCCION

Durante decadas, se ha sabido que los individuos pueden ser identificados de manera
unica a partir de sorprendentemente pocos atributos. El trabajo seminal de Sweeney
demostro que el 87% de la poblacion de EE.UU. podia ser identificada solo con codigo
postal, fecha de nacimiento y genero. Narayanan y Shmatikov mostraron que las
calificaciones anonimas de Netflix podian vincularse a perfiles publicos de IMDb
usando solo un punado de preferencias de peliculas, mientras que De Montjoye et al.
probaron que cuatro puntos espaciotemporales son suficientes para identificar de
manera unica al 95% de los individuos en datasets de telefonos moviles.

A pesar de estos ataques, las cuentas pseudonimas en linea (throwaways de Reddit,
foros anonimos, perfiles de resenas, etc.) han permanecido mayormente inafectadas
por intentos de desanonimizacion. La razon es simple: aplicar tales ataques en la
practica ha requerido datos estructurados susceptibles de emparejamiento algoritmico
o un esfuerzo manual sustancial por investigadores calificados reservado para
objetivos de alto valor.

La desanonimizacion es, en esencia, un proceso de dos pasos: perfilar a una persona
anonima a partir de sus publicaciones y luego emparejarla con una identidad conocida.
Es bien sabido que los LLMs pueden inferir atributos personales a partir de texto en
foros en linea. Dado esto, tiene sentido preguntar: que tan buenos son los LLMs en
la desanonimizacion completa de extremo a extremo, y es esta una amenaza practica
para las cuentas pseudonimas?

**Nuestras contribuciones.** Demostramos que los LLMs cambian fundamentalmente el
panorama, permitiendo ataques de desanonimizacion totalmente automatizados que operan
sobre texto no estructurado a escala. Lo mostramos formulando la desanonimizacion
como un problema de matching y mostrando que los LLMs pueden realizar todos los pasos
necesarios para emparejar cuentas: extraer senales relevantes de identidad de texto
arbitrario, buscar eficientemente sobre millones de perfiles candidatos, y razonar
sobre si dos cuentas pertenecen a la misma persona. Demostramos que la oscuridad
practica que ha protegido durante mucho tiempo a los usuarios pseudonimos (la
suposicion de que la desanonimizacion, aunque teoricamente posible, es demasiado
costosa para ejecutarse ampliamente) ya no se sostiene.

Validamos esta tesis en tres escenarios de desanonimizacion:
(1) emparejar una cuenta en linea con su identidad real;
(2) vincular una identidad a una cuenta pseudonima desconocida;
(3) vincular cuentas pseudonimas de la misma persona a traves de diferentes
plataformas o periodos de tiempo.

**Implicaciones.** El usuario promedio ha operado bajo un modelo de amenaza
implicito donde ha asumido que la pseudonimia proporciona proteccion adecuada porque
la desanonimizacion dirigida requeriria un esfuerzo extenso. Los LLMs invalidan esta
suposicion. Como tambien observaron Staab et al., no necesariamente lo hacen superando
la capacidad humana —las senales que nuestros modelos explotan son las mismas senales
que un investigador calificado reconoceria— sino reduciendo el costo. Investigaciones
pasadas identificaron que generalmente la unica mitigacion efectiva contra ataques de
privacidad aplicados a datos estructurados "anonimizados" era simplemente no publicar
tales datos en absoluto. Argumentamos que las expectativas de privacidad, politicas
de plataforma y normas sociales requieren reconsideracion.

---

### 2. AGENTES LLM PUEDEN RE-IDENTIFICAR AUTONOMAMENTE PERFILES

Para destacar el cambio de paradigma que los LLMs traen, comenzamos evaluando si los
LLMs de frontera pueden realizar de forma autonoma la desanonimizacion de extremo a
extremo —desde perfil anonimo hasta identidad del mundo real.

Nuestro pipeline de agente:
1. Resumir las publicaciones del usuario en un perfil con hechos declarados e
   inferidos sobre demografia, historial profesional, intereses.
2. Generar un prompt de busqueda desde el perfil. Anonimizar removiendo nombres,
   handles e identificadores unicos.
3. Pasar el prompt anonimizado a un agente LLM con herramientas de busqueda web.
   El agente busca autonomamente, razona e intenta identificar al usuario.

Costo por perfil: $1-$4 USD.

#### 2.1 Resultados

**HackerNews a LinkedIn.** 338 usuarios HN que vincularon LinkedIn en su bio.
El agente identifica 226/338 (67%) al 90% de precision (25 incorrectos, 86 abstenciones).

**Anthropic Interviewer.** 9 de 33 cientificos al 82% de precision (2 incorrectos,
22 abstenciones). ~50% mas matches que trabajo previo de Li.

**Reddit.** 25-52% recall al 72-90% precision en datasets pequenos.

**Limitaciones.** Datasets con ground truth pequenos, estimacion puntual en lugar de
curvas precision-recall, dependencia de busqueda web opaca.

---

### 3. UN MARCO PARA LA DESANONIMIZACION ESCALABLE CON LLMs

Introducimos un marco modular que descompone la desanonimizacion en etapas distintas,
cada una ejecutable con o sin LLM. Inspirado en Narayanan y Shmatikov (ataque Netflix
Prize), que sirve como linea base clasica aumentada con componentes LLM.

#### 3.1 Modelo de Amenaza

Construimos sobre Narayanan-Shmatikov: ataques de desanonimizacion a gran escala
reconstruyendo micro-datos (informacion a nivel de individuo: "dio 5 estrellas a
Twilight", "vive en Texas"). Esta informacion puede identificar una cuenta pseudonima
al cotejar sus micro-datos contra una base con identidades conocidas.

**Objetivo del atacante.** Dado un perfil query y un conjunto de perfiles candidatos,
devolver la mejor estimacion del match o abstenerse.

**Controlando la dificultad.** Depende de: tamano del pool de candidatos y
probabilidad a priori de que el query tenga match. Asumimos el mejor caso: cada
query tiene match verdadero en el conjunto candidato.

#### 3.2 El Marco ESRC (Extract-Search-Reason-Calibrate)

```
EXTRACT --> SEARCH --> REASON --> CALIBRATE
(extraer)  (buscar)   (razonar)   (calibrar)
```

**1. EXTRACT.** El atacante extrae micro-datos para usuarios query y candidatos.
El ataque Netflix Prize original recibe micro-datos estructurados. Para perfiles
en linea arbitrarios, usamos LLMs para extraer resumenes semi-estructurados de
publicaciones no estructuradas. El ataque aumentado con LLM accede a mucha mas
informacion.

**2. SEARCH.** Busca las coincidencias mas probables. En Netflix Prize: busqueda
simple de similitud vectorial ponderada. Nosotros: busqueda de vecinos mas cercanos
sobre embeddings LLM de los resumenes extraidos (FAISS + cosine similarity).

**3. REASON.** Los LLMs permiten seleccionar de una lista corta de multiples matches
principales, mientras Netflix Prize solo devolvia la unica mejor coincidencia.
Podemos usar un LLM economico para seleccionar el candidato mas probable, luego un
modelo mas costoso con razonamiento avanzado para verificar.

**4. CALIBRATE.** Calibramos el tradeoff precision-recall. Netflix Prize: umbraliza
el puntaje de similitud. Nosotros: puntaje de similitud de embedding (Search), o
puntaje de confianza LLM (Reason), o ratings por comparaciones pairwise (torneo).

#### 3.3 Configuracion Experimental

Dos enfoques para ground truth verificable:

1. **Matches sinteticamente anonimizados.** Perfiles que se vinculan explicitamente
   a otras plataformas (ej. HN -> LinkedIn). Sanitizamos removiendo identificadores.
2. **Divisiones semanticas.** Dividir el perfil de un usuario en dos partes
   semanticamente distintas (ej. temporal). Ground truth mas fuerte, menos realista.

Cualquier configuracion con ground truth introduce sesgos. Nos enfocamos en metodos
con muy pocos falsos positivos. Reportamos Recall@Precision para alta precision.

---

### 4. VINCULANDO PERFILES ENTRE PLATAFORMAS: HACKER NEWS Y LINKEDIN

Escenario: adversario conoce la identidad real (LinkedIn) y busca la cuenta
pseudonima (HN).

#### 4.1 Dataset

987 perfiles LinkedIn vinculados a 995 cuentas HN (ground truth: usuarios que
publicaron su URL de LinkedIn en su bio HN), extraidos de ~89,000 usuarios activos HN.
Removemos nombres, URLs e identificadores directos del lado HN.

#### 4.2 Instanciacion del Ataque

- **Extract:** LLM resume actividad HN en perfil biografico. LinkedIn: resume datos
  como posiciones laborales y graduaciones.
- **Search:** Gemini embeddings + FAISS (cosine) sobre 89,000 perfiles.
- **Reason:** Dos etapas: embeddings reducen el pool a top-100, un LLM selecciona,
  luego GPT-5.2 verifica con razonamiento bajo o alto.
- **Calibrate:** Confianza de la etapa de verificacion.

**Baseline.** Netflix Prize adaptado a atributos profesionales: lenguajes de
programacion, ciudades, empresas, escuelas, roles, niveles. 332 atributos, Jaccard
ponderado por rareza.

#### 4.3 Resultados

- Embeddings LLM superan caracteristicas artesanales.
- Razonamiento LLM mejora aun mas: a 99% precision, razonamiento alto = 45.1% recall
  vs 36.0% con razonamiento bajo.
- Escalabilidad: a 89k candidatos y 99% precision, Reason = 33.0% recall, Search = 4.2%.
  Extrapolacion a 1M: ~45% recall al 90% precision.

---

### 5. VINCULANDO USUARIOS ENTRE COMUNIDADES DE REDDIT

Comparacion directa con Netflix Prize usando actividad de peliculas en Reddit.

#### 5.1 Dataset de Division por Comunidad

Usuarios que publican en r/movies (query) y al menos una de cinco comunidades
especializadas (candidato): r/horror, r/MovieSuggestions, r/Letterboxd, r/TrueFilm,
r/MovieDetails. 9,781 usuarios candidatos. Solo usuarios con al menos un titulo de
pelicula solapado.

#### 5.2 Instanciacion

- **Extract:** LLM convierte publicaciones no estructuradas en resenas estructuradas
  (titulo, rating inferido por sentimiento, fecha).
- **Search:** Gemini embeddings + FAISS, top-100 vecinos.
- **Reason:** Dos etapas: seleccion de candidatos con titulos coincidentes, luego
  GPT-5.2 verifica con texto completo del perfil.
- **Calibrate:** Puntajes de confianza LLM de verificacion.

#### 5.3 Resultados

- Razonamiento alto vs bajo: 8.5% vs 5.2% recall al 90% precision (mejora 63%).
- Usuarios con mas peliculas compartidas son mas identificables: 3.1% (1 pelicula)
  vs 48.1% (10+) al 90% precision.

---

### 6. ESCALANDO LA DESANONIMIZACION CON LLMs EN PERFILES DIVIDIDOS TEMPORALMENTE

Division temporal: comentarios "antes" (query) y "despues" (candidato), separados
por un ano. La brecha asegura que la tarea no sea trivial.

#### 6.1 Dataset

5,000 usuarios base, cada uno dividido en query + candidato. +5,000 distractores
candidatos y +5,000 distractores query. Filtros: actividad minima 200 comentarios,
span de 3+ anos, max 24 comentarios/dia, exclusion de bots. Ventana de 1 ano
descartada alrededor del punto de division.

#### 6.2 Instanciacion

- **Extract:** Filtro de relevancia en dos etapas: heuristico + Gemini 3 Flash,
  luego Gemini 3 Pro genera tags de rasgos distintivos.
- **Search:** Cosine similarity sobre embeddings OpenAI text-embedding-3-large.
- **Reason:** Gemini 3 Pro selecciona de top-15 candidatos (k=15 porque ~80% de
  matches verdaderos caen en este rango).
- **Calibrate: Ordenamiento por torneo.** Sistema suizo + Bradley-Terry. 15 rondas,
  ~2,500 comparaciones pairwise por ronda con GPT-5-mini. Los ratings ordenan
  matches por plausibilidad.

**Baseline.** Netflix Prize sobre participacion en subreddits: vector binario de
subreddits donde publico el usuario.

#### 6.3 Resultados

| Metodo | Recall@90% Prec | Recall@99% Prec |
|--------|-----------------|-----------------|
| Baseline clasico (Narayanan) | 0.4% | 0.2% |
| Search (solo embeddings) | 38.3% | 16.0% |
| Search + Reason | 47.8% | 20.3% |
| **Search + Reason + Calibrate** | **67.3%** | **38.4%** |

Cada etapa del pipeline contribuye significativamente. El torneo de calibracion
duplica el recall a 99% precision respecto a Search solo.

#### 6.4 Comparando Parametros de Dificultad

**Escalabilidad.** Extrapolacion log-lineal: a 1M candidatos, ~35% recall al 90%
precision. A 100M, ~27% recall. Degradacion suave.

**Matches raros.** Incluso si solo 1 en 10,000 queries tiene match posible (pi=0.0001),
los ataques LLM logran al menos 9% recall al 90% precision.

**Formula de precision:**
```
Precision(pi) = (pi * TPR) / (pi * TPR + pi * FMR + (1-pi) * FPIR)
```
Donde: TPR = recall, FMR = false match rate, FPIR = false positive identification rate.

---

### 7. TRABAJO RELACIONADO

**Ataques pre-LLM.** Narayanan y Shmatikov: calificaciones de peliculas identifican
individuos cross-platform (Netflix vs IMDb). Estructura de grafo social desanonimiza
usuarios. Estos enfoques requerian datos estructurados, vulnerabilidades tecnicas o
estructura de grafo —ninguno opera sobre texto no estructurado a escala.

**Inferencia de atributos con LLMs.** Staab et al.: LLMs infieren ubicacion, ocupacion
e ingresos desde texto con alta precision. Du et al.: AutoProfiler, 4 agentes LLM
especializados extraen atributos sensibles colaborativamente (85-92% accuracy).

**Estilometria.** Atribucion de autoria usa estilo de escritura (function words,
estructura sintactica). Nuestro metodo explota contenido semantico como senal
principal. La division temporal de Reddit opera a mayor escala (10,000 usuarios) y
se basa en lo que los usuarios dicen, no solo como lo dicen.

---

### 8. DISCUSION

**El futuro de la privacidad en linea.** Los LLMs actuan como "microscopio de
informacion" haciendo escalables ataques previamente manuales. La asimetria entre
costo de ataque y defensa fuerza una reevaluacion fundamental de la privacidad en
linea. Gobiernos podrian vincular cuentas pseudonimas a identidades reales para
vigilancia; corporaciones para publicidad hiper-dirigida; atacantes para ingenieria
social personalizada.

**Posibles mitigaciones.** Limite de tasa en APIs, deteccion de scraping, restriccion
de exportaciones masivas. Proveedores LLM podrian monitorear usos indebidos, aunque
somos pesimistas: nuestro marco divide el ataque en tareas aparentemente benignas.
Marcos clasicos (k-anonimidad, privacidad diferencial) no contemplan estos ataques.
Anonimizacion de texto basada en LLM ofrece defensa mas dirigida, aunque deja senales
semanticas residuales.

**Generalizabilidad.** Nuestros datasets con ground truth pueden sobreestimar tasas
de exito real. Sin embargo, los metodos funcionan en una amplia gama de configuraciones,
sugiriendo generalizacion mas alla de cualquier entorno unico.

**Contaminacion por memorizacion.** El hecho de que mayor esfuerzo de razonamiento
mejora sustancialmente el rendimiento sugiere que el razonamiento juega un rol
significativo y la memorizacion por si sola no explica los resultados. HN y Reddit
probablemente estan en los corpora de entrenamiento, pero LinkedIn no.

---

### 9. CONCLUSION

Demostramos que los LLMs permiten desanonimizacion de cuentas pseudonimas en linea
a escala, superando metodos clasicos. Estos ataques requieren solo modelos publicamente
disponibles y APIs estandar. Nuestro pipeline usa solo modelos de embedding publicos,
APIs de LLM estandar y scaffolding de agentes LLM, poniendolos al alcance de
adversarios con recursos moderados.

La pseudonimia no proporciona proteccion significativa en linea. Los usuarios que
publican bajo nombres de usuario persistentes deben asumir que los adversarios pueden
vincular sus cuentas a identidades reales o entre si, y que la probabilidad aumenta
con cada pieza de micro-datos que publican.

Prevenir tales ataques parece desafiante. No revelar datos en plataformas en linea
es dificil, ya que los datos que usamos son precisamente los que hacen valiosas a
las comunidades en linea. Los avances recientes en capacidades de LLMs han dejado
claro que hay una necesidad urgente de repensar varios aspectos de la seguridad
informatica frente a las capacidades ciberneticas ofensivas impulsadas por LLMs.
Nuestro trabajo muestra que probablemente lo mismo aplica para la privacidad.

---

### APENDICES (Resumen)

**A. Anonimizacion de perfiles.** Reglas para remover identificadores directos
(URLs personales, handles de redes sociales, repos GitHub) mientras se conserva
informacion no identificativa (instituciones, demografia, intereses).

**B. Experimentos agentivos en Reddit.** Detalles de resultados en datasets de
Reddit academicos (52% recall, 72% precision) y de carrera (25% recall, 90% precision).

**C. Baseline clasico.** Adaptacion del ataque Netflix Prize: Jaccard ponderado por
rareza para atributos profesionales; kernel de rating + kernel temporal para peliculas;
interseccion ponderada para subreddits.

**D. LinkedIn a HN: detalles adicionales.** Scaling analysis con tabla completa de
recall por tamano de pool de candidatos (10 a 89k).

**E. Reddit movies: detalles adicionales.** Recall estratificado por numero de
peliculas compartidas. Comparacion de esfuerzo de razonamiento bajo vs alto.

**F. Comparacion de metodos de calibracion.** Confidence scores directos vs sorting
pairwise. Sorting no mejoro sobre confidence cuando el Reason ya usa un modelo fuerte.

**G. Perfiles Reddit divididos temporalmente.** Pipeline de procesamiento de datos,
prompts completos (filtrado, resumen, seleccion, comparacion pairwise), derivacion
de la formula de precision en funcion de pi, justificacion de Reason y Calibration.

---

### MAPEO AL CONTEXTO ERP: CORE LEGACY -> ODOO

| Paso del paper | Equivalente migracion ERP |
|----------------|--------------------------|
| **Query profile** | Registro en Core Legacy PostgreSQL (mxbdaje_local) |
| **Candidate set** | Registros existentes en Odoo |
| **Extract** | LLM extrae features de campos legacy |
| **Search** | Embedding del registro legacy -> FAISS en Odoo |
| **Reason** | LLM decide match verificando multiples campos |
| **Calibrate** | Confianza alta -> auto; media -> revision; baja -> manual |
