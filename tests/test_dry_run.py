"""
Dry-run test del pipeline de matching sin conexion a Odoo ni DB legacy.
Usa datos sinteticos para validar que el pipeline funciona.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from matching_pipeline.pipeline import MatchPipeline

# Datos sinteticos simulando registros legacy (query) y Odoo (candidates)
QUERY_RECORDS = [
    {
        "rfc": "ABC123456789",
        "razon_social": "Comercializadora El Sol SA de CV",
        "ciudad": "Monterrey",
        "estado": "Nuevo Leon",
        "telefono": "8188887777",
    },
    {
        "rfc": "XYZ987654321",
        "razon_social": "Distribuidora La Estrella S de RL",
        "ciudad": "Guadalajara",
        "estado": "Jalisco",
        "telefono": "3333334444",
    },
    {
        "rfc": "DEF555666777",
        "razon_social": "Refrescos del Norte SA",
        "ciudad": "Tijuana",
        "estado": "Baja California",
        "telefono": "6641112222",
    },
]

CANDIDATE_RECORDS = [
    {
        "id": 101,
        "rfc": "ABC123456789",
        "razon_social": "El Sol Comercializadora",
        "ciudad": "Monterrey",
        "estado": "Nuevo Leon",
        "telefono": "8188887777",
    },
    {
        "id": 102,
        "rfc": "",
        "razon_social": "Distribuidora La Estrella SA",
        "ciudad": "Guadalajara",
        "estado": "Jalisco",
        "telefono": "3333334444",
    },
    {
        "id": 103,
        "rfc": "ZZZ000111222",
        "razon_social": "Bebidas del Bajio",
        "ciudad": "Leon",
        "estado": "Guanajuato",
        "telefono": "4779998888",
    },
    {
        "id": 104,
        "rfc": "DEF555666777",
        "razon_social": "Refrescos del Norte",
        "ciudad": "Tijuana",
        "estado": "Baja California",
        "telefono": "6641112222",
    },
    {
        "id": 105,
        "rfc": "WWW444333222",
        "razon_social": "Aguas del Sur",
        "ciudad": "Merida",
        "estado": "Yucatan",
        "telefono": "9995556666",
    },
]

FIELD_MAP = {
    "rfc": "RFC",
    "razon_social": "Razon Social",
    "ciudad": "Ciudad",
    "estado": "Estado",
    "telefono": "Telefono",
}

EXPECTED_MATCHES = {
    "ABC123456789": 101,  # Mismo RFC, nombres similares, misma ciudad
    "XYZ987654321": 102,  # Sin RFC en candidato, pero nombre similar + misma ciudad
    "DEF555666777": 104,  # Mismo RFC, nombre similar
}


def run_test():
    pipeline = MatchPipeline()

    print("Indexando candidatos Odoo...")
    pipeline.preparacion_index_candidates(
        CANDIDATE_RECORDS,
        id_field="id",
        field_map=FIELD_MAP,
    )

    print("\nEjecutando matching...")
    results = []
    for rec in QUERY_RECORDS:
        qid = rec["rfc"]
        result = pipeline.match_one(rec, qid, FIELD_MAP)
        results.append(result)

        expected = EXPECTED_MATCHES.get(qid)
        status = "OK" if expected and str(result.candidate_id) == str(expected) else "??"
        print(f"\n  Query: {rec['razon_social'][:40]}")
        print(f"  Match: {result.candidate_id} (esperado: {expected}) [{status}]")
        print(f"  Conf:  {result.confidence:.0%} | Tier: {result.tier}")
        print(f"  Razon: {result.reason[:80]}")

    stats = pipeline.stats(results)
    print(f"\n=== ESTADISTICAS ===")
    print(f"  Total:   {stats['total']}")
    print(f"  Auto:    {stats['auto']} ({stats['auto_pct']}%)")
    print(f"  Review:  {stats['review']} ({stats['review_pct']}%)")
    print(f"  Manual:  {stats['manual']} ({stats['manual_pct']}%)")

    correct = sum(
        1
        for r in results
        if r.query_id in EXPECTED_MATCHES
        and str(r.candidate_id) == str(EXPECTED_MATCHES[r.query_id])
    )
    print(f"\n  Matches correctos: {correct}/{len(EXPECTED_MATCHES)}")


if __name__ == "__main__":
    import sys

    # Verifica que las variables de entorno esten configuradas
    groq_key = os.environ.get("GROQ_API_KEY", "")
    gemini_key = os.environ.get("GEMINI_API_KEY", "")

    if not groq_key or groq_key == "gsk_tu_key_aqui":
        print("Configura GROQ_API_KEY en .env (gratis en console.groq.com)")
        sys.exit(1)
    if not gemini_key:
        print("Configura GEMINI_API_KEY en .env (gratis en aistudio.google.com)")
        sys.exit(1)

    run_test()
