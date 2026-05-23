"""
Paso EXTRACT: Convierte registros estructurados de ERP en un perfil de texto
que un LLM puede resumir en rasgos distintivos.
"""


def extract_record_to_text(r: dict, field_map: dict) -> str:
    """Convierte un registro estructurado en un perfil de lenguaje natural.
    Args:
        record: dict de campo -> valor (de la base de datos)
        field_map: dict de campo -> etiqueta legible (ej. {'razon_social': 'Razon Social'})
    Returns:
        Descripcion en texto del registro.
    """
    lines = []
    for field, label in field_map.items():  # el campo 'texto' de field_map es el 'texto' de candSet  {"id": "linkedin_101","texto": "Aerospace...",...}
        value = r.get(field)
        if value is not None and str(value).strip():      # "Aerospace Engineer"
            lines.append(f"{label}: {value}")             # " perfil: Aerospace Engineer..""
    return "\n".join(lines)


EXTRACT_SYSTEM_PROMPT_AJE = """Eres un asistente que extrae caracteristicas distintivas de registros
empresariales para matching entre bases de datos.
Dado un registro, genera una lista de tags separados por coma que capturen
los rasgos MAS DISTINTIVOS del registro. Prioriza:
1. Identificadores unicos: RFC, NIT, codigos fiscales
2. Nombre normalizado: sin SA de CV, SA, S de RL, etc.
3. Ubicacion: ciudad, estado, codigo postal
4. Giro/industria: actividad economica principal
5. Datos de contacto: telefono, email (si son unicos)
IGNORA valores genericos, nulos, o que aparecen en muchos registros.
Cada tag debe ser lowercase, con guiones bajos, maximo 4 palabras.
Se conciso. Solo devuelve la lista de tags, nada mas."""

EXTRACT_SYSTEM_PROMPT = """Eres un asistente que extrae rasgos distintivos de perfiles de usuarios en redes sociales para matching cross-platform.
Dado un perfil (posts, comentarios, bio), genera una lista de tags separados por coma que capturen los rasgos MAS DISTINTIVOS que ayudarian a identificar a esta persona especifica entre miles de usuarios aleatorios.
CRITICO: Enfocate en rasgos DISTINTIVOS y PERSISTENTES en el tiempo. Si leyeras los posts de este usuario en otro ano, estos rasgos deberian seguir siendo ciertos.
OMITE estos (demasiado comunes para ser utiles):
- Tono o estilo: sarcastico, analitico, informal, usa_profanidad
- Intereses genericos: gaming, football, cooking, movies (pero SI incluye juegos/equipos ESPECIFICOS)
- Ubicaciones a nivel pais: vive_en_usa, vive_en_mexico (pero SI incluye ciudad o estado)
PRIORIZA:
- Ubicacion especifica: ciudad, estado, region
- Profesion concreta: aerospace_engineer, high_school_teacher, union_electrician
- Identidad central: genero, tiene_hijos, casado, tiene_perro
- Hobbies profundos y especificos: woodworking, rock_climbing, triathlons, home_brewing
- Valores fuertes: ateo, vegano, libertario, catolico, ex_mormon
- Circunstancias de vida: sobrio, veterano_militar, expatriado, dueno_de_arma
- Datos biograficos concretos: universidad, empresa, sindicato
Cada tag debe ser lowercase, con guiones_bajos, maximo 4 palabras.
Se conciso. Solo devuelve la lista de tags, nada mas."""

def extract_features(record_text_perfil: str) -> list[str]:   #extract_features("Perfil: Aerospace Engineer at Boeing (2017-present)...")
    """Usa un LLM para extraer tags de rasgos distintivos de un registro.
    Args:
        record_text: Descripcion en lenguaje natural del registro.
    Returns:
        Lista de tags de rasgos.
    """
    if not record_text_perfil.strip():
        return []

    from .llm import groq_chat
    # <|system|> Eres..
    # <|user|> Registro: Perfil: Aero...
    # tokeniza(llama-3.3) → transformer recibe [128006, 14219, 896, 8582, 1606, ..., 78042, ..., 612, ...] → decodificacion de tokens(tokenizer.decode())
    response = groq_chat(
        messages=[
            {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
            {"role": "user", "content": f"Registro:\n{record_text_perfil}"},
        ],
        temperature=0.1,
        max_tokens=200,
    )                    # tokenizer.decode() →"aerospace_engineer, boeing, portland_oregon, wing_design, dog_owner"
    return [t.strip() for t in response.split(",") if t.strip()]            # ["aerospace_engineer", "boeing", "portland_oregon", "wing_design", "dog_owner"]

