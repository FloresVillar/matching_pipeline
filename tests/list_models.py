"""Lista modelos disponibles en Gemini via el nuevo SDK google-genai."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from dotenv import load_dotenv
load_dotenv()

from google import genai as google_genai

api_key = os.getenv("GEMINI_API_KEY", "")
if not api_key:
    print("Falta GEMINI_API_KEY en .env")
    sys.exit(1)

client = google_genai.Client(api_key=api_key)

print("Listando modelos disponibles en Gemini (API v1beta)...")
print("=" * 70)
for model in client.models.list():
    name = model.name
    methods = []
    if hasattr(model, 'supported_generation_methods'):
        methods = model.supported_generation_methods or []
    methods_str = ", ".join(methods) if methods else "(ninguno)"
    print(f"  {name}")
    print(f"    metodos: {methods_str}")
    print()
