"""Verifica que modelo de embedding funciona con embedContent."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from dotenv import load_dotenv
load_dotenv()
from google import genai as google_genai

api_key = os.getenv("GEMINI_API_KEY", "")
client = google_genai.Client(api_key=api_key)

for model_name in ["gemini-embedding-001", "models/gemini-embedding-001"]:
    print(f"Probando: {model_name}")
    try:
        resp = client.models.embed_content(model=model_name, contents=["test"])
        dim = len(resp.embeddings[0].values)
        print(f"  OK -> {dim} dimensiones")
    except Exception as e:
        print(f"  FALLO -> {e}")
    print()
