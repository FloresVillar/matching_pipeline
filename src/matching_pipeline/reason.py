# Paso REASON: El LLM evalua los top-k candidatos y elige el mejor match.


REASON_SYSTEM_PROMPT_AJE = """Eres un verificador de matching entre dos bases de datos empresariales.
Se te dara un registro QUERY (origen, base legacy) y k registros CANDIDATE
(destino, Odoo). Determina cual candidato (si alguno) corresponde al mismo
registro que el query.
Reglas:
- Un match verdadero debe compartir MULTIPLES rasgos distintivos
- RFC/NIT identico es evidencia muy fuerte
- Nombre similar + misma ciudad/estado es evidencia moderada
- Si ningun candidato comparte suficientes rasgos, responde "NINGUNO"
- Da un nivel de confianza: ALTA (>85%), MEDIA (50-85%), BAJA (<50%)
Responde en formato json:
{"candidato": <indice 1-k o null>, "confianza": <0-100>, "razon": "<breve>"}"""

REASON_SYSTEM_PROMPT = """Eres un verificador de matching entre perfiles de usuarios en distintas plataformas (ej. Reddit/HN -> LinkedIn).

Se te dara un perfil QUERY (pseudonimo, extraido de posts/comentarios) y k perfiles CANDIDATE (identidad real, ej. LinkedIn). Determina cual candidato (si alguno) corresponde a la misma persona que el query.

Reglas:
- Un match verdadero debe compartir MULTIPLES rasgos distintivos persistentes
- Ubicacion a nivel ciudad es evidencia fuerte
- Misma profesion + misma ciudad es evidencia muy fuerte
- Combinacion de hobby poco comun + ubicacion es evidencia moderada
- Hobbies genericos (gaming, football, cooking) por si solos NO son evidencia suficiente
- Si ningun candidato comparte suficientes rasgos distintivos, responde "NINGUNO"
- Da un nivel de confianza: ALTA (>85%), MEDIA (50-85%), BAJA (<50%)

Responde en formato json:
{"candidato": <indice 1-k o null>, "confianza": <0-100>, "razon": "<breve>"}"""
# query_text = "aerospace_engineer, boeing, portland_oregon, wing_design, dog_owner"
#   candidates = [
#   {"id": "linkedin_101", "text": "aerospace_engineer, boeing, portland_oregon...", "score": 0.87},
#    {"id": "linkedin_205", "text": "software_engineer, austin_texas...",             "score": 0.76},
#    {"id": "linkedin_042", "text": "nurse, miami_florida, catolica...",              "score": 0.65},
#    ...  # 15 dicts
# ]
def reason_match(query_text: str, candidates: list[dict]) -> dict:
    """Pide al LLM que elija el mejor match entre los candidatos.
    Args:
        query_text: Descripcion en texto del registro query.
        candidates: Lista de dicts con claves 'id', 'text' para los registros candidatos.
    Returns:
        dict con claves: candidato, confianza, razon.
    """
    if not candidates:
        return {"candidato": None, "confianza": 0, "razon": "sin candidatos"}

    candidate_text = ""
    for i, c in enumerate(candidates, 1):
        candidate_text += f"\nCANDIDATE {i} (ID={c['id']}):\n{c['text']}\n"

    user_msg = f"QUERY:\n{query_text}\n{candidate_text}"

    import json
    from .llm import groq_chat

    response = groq_chat(
        messages=[
            {"role": "system", "content": REASON_SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.1,
        max_tokens=300,
        json_mode=True,
    )                                #{"candidato": 3, "confianza": 87, "razon": "misma ciudad y mismo RFC"}
    result = json.loads(response)   #{"candidato": 3, "confianza": 87, "razon": "misma ciudad y mismo RFC"}
    result["confidence"] = float(result.get("confianza", 0)) / 100.0
    return result
    # result (dict final, ahora con 4 keys)
    #{
    #   "candidato": 3,
    #   "confianza": 87,       ← original (int string)
    #   "razon": "misma ciudad y mismo RFC",
    #   "confidence": 0.87     ← nueva key (float normalizado)
    #   }