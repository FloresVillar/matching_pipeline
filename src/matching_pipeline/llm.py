"""
Cliente LLM centralizado. Chat via Groq (gratuito), embeddings via Google Gemini (gratuito, como el paper).
Usa el mismo patron que agentes/llm.py: un solo punto de configuracion.
"""

import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

# --- chat (Groq, gratuito, en la nube) ---

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "gsk_tu_key_aqui")
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
CHAT_MODEL = os.getenv("MATCH_CHAT_MODEL", "llama-3.3-70b-versatile")

chat_client = OpenAI(api_key=GROQ_API_KEY, base_url=GROQ_BASE_URL)


def groq_chat(messages: list[dict], max_tokens: int = 300, temperature: float = 0.1, json_mode: bool = False) -> str:
    """Llamada unificada al modelo de chat (Groq)."""
    kwargs = dict(
        model=CHAT_MODEL,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    response = chat_client.chat.completions.create(**kwargs)
    return response.choices[0].message.content


# --- embeddings (Google Gemini, gratuito, mismo stack que el paper) ---

from google import genai as google_genai

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
EMBED_MODEL = os.getenv("MATCH_EMBED_MODEL", "gemini-embedding-001")

_embed_client = None

def _get_embed_client():
    global _embed_client
    if _embed_client is None:
        _embed_client = google_genai.Client(api_key=GEMINI_API_KEY)
    return _embed_client

def gemini_embed(texts: list[str]) -> list[list[float]]:
    """Genera embeddings via Gemini (cloud, 1500 req/dia gratis)."""
    client = _get_embed_client()
    resp = client.models.embed_content(model=EMBED_MODEL, contents=texts)
    return [e.values for e in resp.embeddings]
