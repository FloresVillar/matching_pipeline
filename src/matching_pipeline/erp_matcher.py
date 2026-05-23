"""
Adaptador especifico ERP para migracion AJE Mexico (Big Magic -> Odoo 19).

Incluye mapas de campos preconfigurados para matching entre la base de datos
legacy PostgreSQL (mxbdaje_local) y los modelos de Odoo.
"""

import psycopg2
from .pipeline import MatchPipeline, MatchResult


# ---------- field maps ----------

INSUMO_FIELD_MAP = {
    "codigo": "Codigo Insumo",
    "descripcion": "Descripcion",
    "unidad_medida": "Unidad de Medida",
    "familia": "Familia",
    "proveedor": "Proveedor",
    "costo_std": "Costo Estandar",
}

ARTICULO_FIELD_MAP = {
    "codigo": "Codigo Articulo",
    "descripcion": "Descripcion",
    "linea": "Linea de Produccion",
    "sabor": "Sabor",
    "presentacion": "Presentacion",
    "envase": "Tipo de Envase",
    "volumen": "Volumen",
}

CLIENTE_FIELD_MAP = {
    "rfc": "RFC",
    "razon_social": "Razon Social",
    "nombre_comercial": "Nombre Comercial",
    "calle": "Calle",
    "numero": "Numero",
    "colonia": "Colonia",
    "ciudad": "Ciudad",
    "estado": "Estado",
    "codigo_postal": "Codigo Postal",
    "telefono": "Telefono",
    "email": "Email",
    "giro": "Giro",
}

PROVEEDOR_FIELD_MAP = {
    "rfc": "RFC",
    "razon_social": "Razon Social",
    "nombre_comercial": "Nombre Comercial",
    "calle": "Calle",
    "numero": "Numero",
    "colonia": "Colonia",
    "ciudad": "Ciudad",
    "estado": "Estado",
    "codigo_postal": "Codigo Postal",
    "telefono": "Telefono",
    "email": "Email",
    "giro": "Giro",
}

FIELD_MAPS = {
    "insumo": INSUMO_FIELD_MAP,
    "articulo": ARTICULO_FIELD_MAP,
    "cliente": CLIENTE_FIELD_MAP,
    "proveedor": PROVEEDOR_FIELD_MAP,
}


# ---------- legacy DB connection ----------

LEGACY_DB_CONFIG = {
    "host": "100.119.5.108",
    "port": 5432,
    "dbname": "mxbdaje_local",
    "user": "postgres",
    "password": "051002",
}


def connect_legacy():
    """Conecta a la base de datos legacy PostgreSQL."""
    return psycopg2.connect(**LEGACY_DB_CONFIG)


def fetch_legacy_records(conn, entity: str, limit: int = 0) -> list[dict]:
    """Obtiene registros de la BD legacy para un tipo de entidad.

    Args:
        conn: Conexion psycopg2.
        entity: Uno de 'insumo', 'articulo', 'cliente', 'proveedor'.
        limit: Maximo de registros a obtener (0 = todos).

    Returns:
        Lista de dicts con los valores de los campos.
    """
    queries = {
        "insumo": "SELECT codigo, descripcion, und_med AS unidad_medida, "
                  "familia, proveedor, costo_std FROM insumos",
        "articulo": "SELECT codigo, descripcion, linea, sabor, presentacion, "
                    "envase, volumen FROM articulos",
        "cliente": "SELECT rfc, razon_social, nombre_comercial, calle, numero, "
                   "colonia, ciudad, estado, codigo_postal, telefono, email, giro "
                   "FROM clientes",
        "proveedor": "SELECT rfc, razon_social, nombre_comercial, calle, numero, "
                     "colonia, ciudad, estado, codigo_postal, telefono, email, giro "
                     "FROM proveedores",
    }
    query = queries.get(entity)
    if not query:
        raise ValueError(f"Entidad desconocida: {entity}")

    if limit > 0:
        query += f" LIMIT {limit}"

    cur = conn.cursor()
    cur.execute(query)
    columns = [desc[0] for desc in cur.description]
    records = [dict(zip(columns, row)) for row in cur.fetchall()]
    cur.close()
    return records


# ---------- Odoo candidate provider ----------

class OdooCandidateProvider:
    """Provee registros candidatos desde Odoo para indexar en FAISS."""

    def __init__(self, odoo_env):
        """odoo_env puede ser un entorno de Odoo o un dict de registros."""
        self.env = odoo_env

    def get_products(self, model="product.template") -> list[dict]:
        """Obtiene productos de Odoo como dicts candidatos."""
        records = self.env[model].search_read([], ["id", "name", "default_code", "barcode", "type"])
        return [
            {
                "id": r["id"],
                "codigo": r.get("default_code", "") or "",
                "descripcion": r.get("name", ""),
            }
            for r in records
        ]

    def get_partners(self, is_company: bool = True) -> list[dict]:
        """Obtiene partners de Odoo como dicts candidatos."""
        domain = [("is_company", "=", is_company)]
        fields = ["id", "name", "vat", "street", "city", "state_id", "zip", "phone", "email", "industry_id"]
        records = self.env["res.partner"].search_read(domain, fields)
        results = []
        for r in records:
            state = r.get("state_id") and r["state_id"][1] or ""
            industry = r.get("industry_id") and r["industry_id"][1] or ""
            results.append(
                {
                    "id": r["id"],
                    "rfc": r.get("vat", "") or "",
                    "razon_social": r.get("name", ""),
                    "nombre_comercial": r.get("name", ""),
                    "calle": r.get("street", "") or "",
                    "ciudad": r.get("city", "") or "",
                    "estado": state,
                    "codigo_postal": r.get("zip", "") or "",
                    "telefono": r.get("phone", "") or "",
                    "email": r.get("email", "") or "",
                    "giro": industry,
                }
            )
        return results


# ---------- main runner ----------

def run_matching(
    entity: str,
    query_limit: int = 50,
    candidate_records: list[dict] = None,
) -> list[MatchResult]:
    """Ejecuta el pipeline completo de matching para un tipo de entidad.

    Args:
        entity: 'insumo', 'articulo', 'cliente' o 'proveedor'.
        query_limit: Maximo de registros legacy a procesar.
        candidate_records: Candidatos Odoo pre-obtenidos (opcional).

    Returns:
        Lista de objetos MatchResult.
    """
    field_map = FIELD_MAPS.get(entity)
    if not field_map:
        raise ValueError(f"Entidad desconocida: {entity}. Usar: {list(FIELD_MAPS.keys())}")

    id_field = "codigo" if entity in ("insumo", "articulo") else "rfc"

    pipeline = MatchPipeline()

    # Index Odoo candidates
    if candidate_records is None:
        print(f"Sin candidatos proporcionados para {entity}. Usa candidate_records=...")
        return []

    print(f"\n=== MATCHING: {entity.upper()} ===\n")
    print(f"Indexando {len(candidate_records)} candidatos Odoo...")
    pipeline.preparacion_index_candidates(candidate_records, id_field="id", field_map=field_map)

    # Fetch legacy queries
    conn = connect_legacy()
    query_records = fetch_legacy_records(conn, entity, limit=query_limit)
    conn.close()
    print(f"Procesando {len(query_records)} registros legacy...")

    # Run pipeline
    results = pipeline.match_batch(query_records, id_field=id_field, field_map=field_map)

    # Stats
    stats = pipeline.stats(results)
    print(f"\nResultados:")
    print(f"  Auto (conf >= 85%):  {stats['auto']} ({stats['auto_pct']}%)")
    print(f"  Review (50-85%):     {stats['review']} ({stats['review_pct']}%)")
    print(f"  Manual (<50%):       {stats['manual']} ({stats['manual_pct']}%)")
    print(f"  Confianza promedio:  {stats['avg_confidence']}")

    return results


def print_results_table(results: list[MatchResult], limit: int = 20):
    """Imprime los resultados como tabla formateada."""
    print(f"\n{'QUERY ID':<20} {'MATCH ID':<20} {'CONF':>6} {'TIER':<8} REASON")
    print("-" * 90)
    for r in results[:limit]:
        qid = r.query_id[:18] if r.query_id else "N/A"
        mid = r.candidate_id[:18] if r.candidate_id else "NONE"
        print(f"{qid:<20} {mid:<20} {r.confidence:>5.0%} {r.tier:<8} {r.reason[:40]}")
    if len(results) > limit:
        print(f"... y {len(results) - limit} resultados mas")


# ---------- CLI entry ----------

if __name__ == "__main__":
    import sys

    entity = sys.argv[1] if len(sys.argv) > 1 else "cliente"

    print("ERP Entity Matcher - Pipeline EXTRACT > SEARCH > REASON > CALIBRATE")
    print(f"Entidad: {entity}")

    # Para correr, necesitas proporcionar los candidatos de Odoo
    print("\nPara usar desde Odoo shell:")
    print(f"  from matching_pipeline.erp_matcher import run_matching, OdooCandidateProvider")
    print(f"  candidates = OdooCandidateProvider(env).get_partners()")
    print(f"  results = run_matching('{entity}', candidate_records=candidates)")
