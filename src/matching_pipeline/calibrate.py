"""
Paso CALIBRATE: Clasifica matches por nivel de confianza para enrutar la accion.
"""

from .config import HIGH_CONFIDENCE_THRESHOLD, LOW_CONFIDENCE_THRESHOLD


def calibrate_classify(confidence: float) -> str:
    """Clasifica un match segun su nivel de confianza.
    Retorna uno de: 'auto' (migrar automatico), 'review' (revision por lote), 'manual' (cola manual).
    """
    if confidence >= HIGH_CONFIDENCE_THRESHOLD:
        return "auto"
    elif confidence >= LOW_CONFIDENCE_THRESHOLD:
        return "review"
    else:
        return "manual"


def calibrate_pairwise_compare(query_text: str,candidate_a: dict,candidate_b: dict,) -> str:
    """Comparacion pairwise estilo Bradley-Terry entre dos candidatos.
    Args:
        query_text: Texto del registro query.
        candidate_a, candidate_b: Dicts de candidato con clave 'text'.
    Returns:
        'A' o 'B' indicando cual es el mejor match.
    """
    prompt = f"""Compara cual de estos dos candidatos es mejor match para el registro QUERY.

QUERY:
{query_text}
MATCH A:
{candidate_a['text']}
MATCH B:
{candidate_b['text']}
Responde solo A o B."""

    from .llm import groq_chat

    response = groq_chat(
        messages=[{"role": "user", "content": prompt}],
        temperature=0.0,
        max_tokens=5,
    )
    return response.strip().upper()
