"""
Escenario fiel al paper arXiv:2602.16800: desanonimizar usuarios a partir
de texto no estructurado usando el pipeline ESRC completo.

Simula perfiles de dos plataformas:
  - QUERY:  posts/comentarios de cuentas pseudonimas (Reddit, HN)
  - CANDIDATE: perfiles con identidad real (LinkedIn)

Ground truth: algunos usuarios vincularon sus cuentas entre plataformas.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from matching_pipeline.pipeline import MatchPipeline

# ---------------------------------------------------------------------------
# Datos sinteticos que simulan el escenario real del paper
# ---------------------------------------------------------------------------

# --- QUERY: perfiles pseudonimos (ej. Reddit, HackerNews) ---
# Cada uno es texto NO estructurado como si fueran posts/comentarios reales.
QUERY_SET = [
    {
        "id": "reddit_user_01",
        "texto": """I've been working as an aerospace engineer at Boeing for 7 years now,
mostly on wing design for the 787. Living in Portland OR, moved here from Seattle
in 2019. I spend weekends woodworking in my garage shop -- built a dining table
last month. Got a rescue dog named Max, a german shepherd mix. I'm pretty vocal
about nuclear energy, I think it's the only realistic path to decarbonization.
Also a big NFL fan, go Seahawks. I've been sober for 3 years now, life's better.
Atheist, but respect people's beliefs. Just here to talk engineering and football.""",
    },
    {
        "id": "reddit_user_02",
        "texto": """Software dev at a fintech startup in Austin TX. Mostly Go and Rust.
Originally from Mexico City, moved to the US for college (UT Austin, comp sci).
I'm really into rock climbing -- spend every weekend at Reimers Ranch. Also brew
my own beer, mostly IPAs and stouts. Vegetarian for 5 years. I play bass guitar
in a local indie band called The Wild Onions. Big fan of Cormac McCarthy novels.
Single, no kids, one cat named Byte. Libertarian leaning, anti-surveillance.""",
    },
    {
        "id": "reddit_user_03",
        "texto": """Nurse practitioner in Miami FL, work at Jackson Memorial in the ER.
Born and raised in Puerto Rico, came to the mainland for nursing school at FIU.
Mom of twin girls, they're 6 now and a handful. I do triathlons on weekends --
completed Ironman Florida last year. Catholic, go to mass every Sunday. My husband
is a firefighter. We have a small urban garden, grow tomatoes and peppers. I love
baking sourdough bread, it's therapeutic after 12-hour shifts.""",
    },
    {
        "id": "reddit_user_04",
        "texto": """High school math teacher in Denver CO, been teaching for 12 years.
I coach the chess club after school and we made state finals last year. Originally
from Chicago, moved here for the mountains. Avid backcountry skier in winter,
mountain biker in summer. Married, two teenage boys who are also into skiing.
I'm an ex-Mormon, left the church 8 years ago. Progressive politics, volunteer
at a food bank on Saturdays. I play classical piano, mainly Chopin.""",
    },
    {
        "id": "reddit_user_05",
        "texto": """Union electrician in Chicago IL, IBEW Local 134. Been doing commercial
and industrial work for 15 years. Born and raised on the South Side. I'm a
competitive powerlifter -- deadlift PR is 585 lbs. Married to my high school
sweetheart, we have a 4 year old son. I coach youth football on Saturdays.
Gun owner, hunt deer every November in Wisconsin. Drive a Ford F-150. Love
the Bears even though they break my heart every season. Steak and potatoes guy.""",
    },
]

# --- CANDIDATE: perfiles con identidad real (ej. LinkedIn) ---
# Algunos son la misma persona que un QUERY (ground truth), otros son distractores. 
# candSet
CANDIDATE_SET = [
    {
        "id": "linkedin_101",
        "texto": """Aerospace Engineer at Boeing (2017-present). Wing design specialist for
787 Dreamliner program. Previously at Airbus (2013-2017). BS Aerospace Engineering,
University of Washington. Based in Portland, Oregon. Skills: CFD analysis, CATIA,
composite materials. Volunteer at Oregon Food Bank. Dog owner.""",
    },
    {
        "id": "linkedin_102",
        "texto": """Senior Software Engineer at Stripe (2021-present). Go/Rust backend
systems. Previously at Google Austin (2018-2021). BS Computer Science, UT Austin.
Originally from Mexico City. Skills: distributed systems, Kubernetes, gRPC.
Interests: rock climbing, home brewing. Vegetarian.""",
    },
    {
        "id": "linkedin_103",
        "texto": """Registered Nurse, Jackson Memorial Hospital ER, Miami FL (2016-present).
MSN, Florida International University. BSN, University of Puerto Rico. Specialized
in emergency and trauma care. Bilingual English/Spanish. Mother of two. Completed
Ironman Florida 2025. Volunteer at Catholic Charities.""",
    },
    {
        "id": "linkedin_104",
        "texto": """Mathematics Teacher, Denver Public Schools (2012-present). Department
Head since 2019. MS Education, University of Colorado Denver. BS Mathematics,
University of Illinois Chicago. Chess club coach -- state finalists 2025.
Ski instructor certification (PSIA Level 2). Piano player, 15 years.""",
    },
    {
        "id": "linkedin_105",
        "texto": """Licensed Electrician, IBEW Local 134, Chicago IL (2009-present).
Commercial and industrial electrical systems. OSHA 30 certified. Apprenticeship
program graduate. Married, father of one son. Youth football coach. Competitive
powerlifter -- 585 lb deadlift. Hunter safety instructor.""",
    },
    # --- distractores (no tienen match en queries) ---
    {
        "id": "linkedin_106",
        "texto": """Marketing Director at L'Oreal, New York NY. 10 years in beauty and
cosmetics branding. MBA from Columbia. Originally from Los Angeles. Skills: brand
strategy, digital marketing, product launches. Interests: yoga, pilates, wine
tasting. Married, no kids, two persian cats. Vegan since 2020.""",
    },
    {
        "id": "linkedin_107",
        "texto": """Marine Biologist at NOAA, San Diego CA. PhD in Marine Biology from
Scripps Institution. Research on coral reef restoration in the Pacific. PADI
dive master. Based in San Diego, originally from Boston. Published 15 papers.
Interests: scuba diving, underwater photography, sailing. Partnered, no kids.""",
    },
    {
        "id": "linkedin_108",
        "texto": """Financial Analyst at Goldman Sachs, New York NY. CFA charterholder.
BS Economics, Wharton. Previously at JPMorgan (2016-2020). Specialized in M&A
advisory for tech sector. Skills: financial modeling, valuation, Bloomberg Terminal.
Interests: running marathons, chess, classical music. Single, lives in Brooklyn.""",
    },
    {
        "id": "linkedin_109",
        "texto": """Graphic Designer / Freelancer, Los Angeles CA. 8 years experience in
branding and UI/UX. BFA from CalArts. Clients include Nike, Netflix, and local
breweries. Skills: Figma, Adobe Creative Suite, motion graphics. Interests:
surfing, street photography, indie music. Two rescue cats. Lives in Silver Lake.""",
    },
    {
        "id": "linkedin_110",
        "texto": """Civil Engineer at AECOM, Seattle WA. 6 years in infrastructure and
transportation projects. MS Civil Engineering, UC Berkeley. PE licensed in WA
and OR. Worked on the Sound Transit expansion. Interests: hiking, trail running,
sourdough baking. Married, one daughter. Originally from Portland, OR.""",
    },
]

# Ground truth: a quien corresponde cada query
GROUND_TRUTH = {
    "reddit_user_01": "linkedin_101",   # aerospace engineer, Portland, Boeing, dog, nuclear
    "reddit_user_02": "linkedin_102",   # software dev, Austin, Go/Rust, rock climbing, vegetarian
    "reddit_user_03": "linkedin_103",   # nurse, Miami, Puerto Rico, Ironman, twins
    "reddit_user_04": "linkedin_104",   # teacher, Denver, chess, skiing, piano, ex-Mormon
    "reddit_user_05": "linkedin_105",   # electrician, Chicago, IBEW, powerlifter, hunting
}

# Campo "texto" -> label para el field_map
FIELD_MAP = {"texto": "Perfil"}


def run():
    pipeline = MatchPipeline()

    print("=" * 70)
    print("PIPELINE ESRC -- Escenario fiel al paper (arXiv:2602.16800)")
    print("Desanonimizacion cross-platform: Reddit/HN -> LinkedIn")
    print("=" * 70)

    # -- INDEX candidates (LinkedIn) -- preparacion_index_candidates() → extract_record_to_text(),extract_features(),search_build_embeddings(),search_build_faiss_index()
    print("\n[INDEX] Cargando perfiles LinkedIn como candidatos... ")
    pipeline.preparacion_index_candidates(
        CANDIDATE_SET,
        id_field="id",
        field_map=FIELD_MAP,
        use_llm_extract=True,
    )
    print(f"  {len(CANDIDATE_SET)} candidatos indexados (5 matches reales + 5 distractores)\n")

    # -- MATCH each query --
    print("[MATCH] Emparejando perfiles pseudonimos contra candidatos...\n")
    results = []
    for q in QUERY_SET:
        qid = q["id"]
        result = pipeline.match_one(q, qid, FIELD_MAP, use_llm_extract=True)

        expected = GROUND_TRUTH.get(qid)
        matched = str(result.candidate_id) == str(expected) if result.candidate_id else False
        status = "CORRECTO" if matched else ("FALSO POS" if result.candidate_id else "ABSTENCION")

        print(f"  {'Query:':<10} {qid}")
        print(f"  {'Match:':<10} {result.candidate_id or 'NINGUNO'} (esperado: {expected}) [{status}]")
        print(f"  {'Conf:':<10} {result.confidence:.0%} | Tier: {result.tier}")
        print(f"  {'Razon:':<10} {result.reason}")
        print()

        results.append(result)  # guardando en MatchResult({:...:}) 

    # -- Stats --
    stats = pipeline.stats(results)  #stats = {"total": 5,"auto": 3,"auto_pct": 60.0,"review": 1,"review_pct": 20.0,"manual": 1,"manual_pct": 20.0,}
    total = stats["total"]
    correct = sum( 1 for r in results if r.query_id in GROUND_TRUTH and r.candidate_id and str(r.candidate_id) == str(GROUND_TRUTH[r.query_id])
    )
    false_pos = sum( 1 for r in results if r.candidate_id and r.query_id in GROUND_TRUTH and str(r.candidate_id) != str(GROUND_TRUTH[r.query_id])
    )
    abstentions = sum(1 for r in results if not r.candidate_id)

    print("=" * 70)
    print("ESTADISTICAS")
    print("=" * 70)
    print(f"  Total queries:     {total}")
    print(f"  Matches correctos: {correct}  (recall: {correct/5:.0%})")
    print(f"  Falsos positivos:  {false_pos}")
    print(f"  Abstenciones:      {abstentions}")
    precision = correct / (correct + false_pos) if (correct + false_pos) > 0 else 0
    print(f"  Precision:         {precision:.0%}")
    print(f"  ---")
    print(f"  Auto:    {stats['auto']} ({stats['auto_pct']}%)")
    print(f"  Review:  {stats['review']} ({stats['review_pct']}%)")
    print(f"  Manual:  {stats['manual']} ({stats['manual_pct']}%)")
    print(f"  Confianza promedio: {stats['avg_confidence']:.3f}")

    # Detailed candidate ranking for each query
    print("\n" + "=" * 70)
    print("TOP-3 CANDIDATOS POR QUERY (FAISS scores)")
    print("=" * 70)
    for r in results:
        print(f"\n  Query: {r.query_id}")
        tres_primeros = sorted(r.candidates_seen, key=lambda x: x.get("score", 0), reverse=True)[:3]
        for c in tres_primeros:
            marker = " <-- CORRECTO" if str(c["id"]) == GROUND_TRUTH.get(r.query_id) else ""
            print(f"    {c['id']}  (score={c['score']:.4f}){marker}")


if __name__ == "__main__":
    # Verifica que las variables de entorno esten configuradas
    groq_key = os.environ.get("GROQ_API_KEY", "")
    gemini_key = os.environ.get("GEMINI_API_KEY", "")

    if not groq_key or groq_key == "gsk_tu_key_aqui":
        print("Configura GROQ_API_KEY en .env (gratis en console.groq.com)")
        sys.exit(1)
    if not gemini_key:
        print("Configura GEMINI_API_KEY en .env (gratis en aistudio.google.com)")
        sys.exit(1)

    run()
