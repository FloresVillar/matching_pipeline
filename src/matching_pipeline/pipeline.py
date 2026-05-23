"""
Orquestador: EXTRACT -> SEARCH -> REASON -> CALIBRATE
"""

import time
from dataclasses import dataclass, field
from typing import Optional

import numpy as np

from .config import SEARCH_TOP_K
from .extract import extract_record_to_text, extract_features
from .search import search_build_embeddings, search_build_faiss_index, search_nearest
from .reason import reason_match
from .calibrate import calibrate_classify


@dataclass
class MatchResult:
    query_id: str
    query_text: str
    candidate_id: Optional[str] = None
    candidate_text: Optional[str] = None    #arrays paralelos
    confidence: float = 0.0
    tier: str = "manual"
    reason: str = ""
    candidates_seen: list = field(default_factory=list)


class MatchPipeline:
    """Pipeline EXTRACT -> SEARCH -> REASON -> CALIBRATE para matching de entidades ERP."""

    def __init__(self):
        self._candidate_texts: list[str] = []
        self._candidate_ids: list[str] = []
        self._candidate_embeddings: Optional[np.ndarray] = None
        self._faiss_index = None

    def preparacion_index_candidates(self,candSet_records: list[dict],id_field: str,field_map: dict,use_llm_extract: bool = False,):
        """Construye el indice FAISS a partir de los registros candidatos de Odoo.
        Args:
            records: Lista de registros candidato (dicts).
            id_field: Campo a usar como ID del registro (ej. 'id', 'code').
            field_map: Mapa de campo -> etiqueta legible para conversion a texto.
            use_llm_extract: Si es True, usa LLM para extraer features de cada registro.
        """
        self._candidate_ids = []
        self._candidate_texts = []

        for r in candSet_records:
            record_text_perfil = extract_record_to_text(r, field_map)      # se extraeran los campos(texto) de field_map : FIELD_MAP = {"texto": "Perfil"}
            if use_llm_extract:                              #" perfil: Aerospace Engineer.."
                tags = extract_features(record_text_perfil)  # ["aerospace_engineer", "boeing", "portland_oregon", "wing_design", "dog_owner"]
                text = ", ".join(tags)                  # → "aerospace_engineer, boeing, portland_oregon, wing_design, dog_owner" , " , ,"..    ",".join es el inverso de split(",")
            self._candidate_texts.append(text)          # → _candidate_texts[0] = "aerospace_engineer, boeing, portland_oregon, wing_design, dog_owner"    
            self._candidate_ids.append(str(r.get(id_field, "")))    # → _candidate_ids[0] = "linkedin_101"

        print(f"  Generando embeddings para {len(self._candidate_texts)} candidatos...")
        t0 = time.time()
        self._candidate_embeddings = search_build_embeddings(self._candidate_texts)  #[[0.023, -0.451, 0.789, ..., 0.312],[-0.312, 0.098, 0.556, ..., 0.145],[0.667, 0.001, -0.234, ..., -0.598]]

        print(f"  Embeddings generados en {time.time() - t0:.1f}s")

        print(f"  Construyendo indice FAISS...")
        t0 = time.time()
        self._faiss_index = search_build_faiss_index(self._candidate_embeddings)
        print(f"  Indice FAISS listo en {time.time() - t0:.1f}s ({self._faiss_index.ntotal} vectores)")   # faiss una instancia  de clase con la matriz de vectores unitarios

    def match_one(self,query_record: dict,query_id: str,field_map: dict,top_k: int = SEARCH_TOP_K,use_llm_extract: bool = True,) -> MatchResult:
        """Ejecuta el pipeline completo sobre un registro query.
        Args:
            query_record: Dict con los campos del registro query.
            query_id: Identificador para este query.
            field_map: Mapa de campo -> etiqueta legible.
            top_k: Numero de candidatos a recuperar de FAISS.
            use_llm_extract: Si debe usar extraccion LLM de features.
        Returns:
            MatchResult con la decision de match.
        """
        if self._faiss_index is None:
            raise RuntimeError("Call preparacion_index_candidates() first.")
        # EXTRACT
        query_text = extract_record_to_text(query_record, field_map)
        if use_llm_extract:
            tags = extract_features(query_text)
            query_text = ", ".join(tags) if tags else query_text
        # SEARCH                                                        search_build_embeddings(["aerospace_engineer, boeing..."])
        query_emb = search_build_embeddings([query_text])[0]            #[0]  # → np.array([0.023, -0.451, 0.789, ...])   # shape (3072,)
        distances, indices = search_nearest(query_emb, self._faiss_index, top_k=top_k)   #distances [0.87, 0.76, 0.65, 0.54, ...]
        # Build candidate list for REASON                                                #indices [  1,    3,    7,   12, ...]
        candidates = []
        for dist, idx in zip(distances, indices): 
            candidates.append({
                    "id": self._candidate_ids[idx],
                    "text": self._candidate_texts[idx],
                    "score": float(dist),})
        #                                                   #canditates=[{"id": "linkedin_101", "text": "aerospace_engineer, boeing, portland_oregon...", "score": 0.87},{"id": "linkedin_205", "text": "software_engineer, austin_texas...",             "score": 0.76},...
        # REASON                                               # query_text = "aerospace_engineer, boeing, portland_oregon, wing_design, dog_owner"
        reason_result = reason_match(query_text, candidates)   #{   "candidato": 3,  "confianza": 87, "razon": "misma ciudad y mismo RFC","confidence": 0.87}
        match_idx = reason_result.get("candidato")
        confidence = reason_result.get("confidence", 0)
        reason_text = reason_result.get("razon", "")
        # CALIBRATE
        tier = calibrate_classify(confidence)
        candidate_id = None
        candidate_text = None
        if match_idx is not None and 1 <= match_idx <= len(candidates):
            c = candidates[match_idx - 1]
            candidate_id = c["id"]
            candidate_text = c["text"]

        return MatchResult(
            query_id=query_id,
            query_text=query_text,
            candidate_id=candidate_id,
            candidate_text=candidate_text,
            confidence=confidence,
            tier=tier,
            reason=reason_text,
            candidates_seen=candidates,
        )

    def stats(self, results: list[MatchResult]) -> dict:
        """Calcula estadisticas resumen de los resultados. Cuantos MatchResult cayeron en cada tier"""
        total = len(results)
        auto = sum(1 for r in results if r.tier == "auto")
        review = sum(1 for r in results if r.tier == "review")
        manual = sum(1 for r in results if r.tier == "manual")
        return {
            "total": total,
            "auto": auto,
            "auto_pct": round(100 * auto / total, 1) if total else 0,
            "review": review,
            "review_pct": round(100 * review / total, 1) if total else 0,
            "manual": manual,
            "manual_pct": round(100 * manual / total, 1) if total else 0,
            "avg_confidence": round(
                sum(r.confidence for r in results) / total, 3
            ) if total else 0,
        }
        #stats = {"total": 5,"auto": 3,"auto_pct": 60.0,"review": 1,"review_pct": 20.0,"manual": 1,"manual_pct": 20.0,
   
    def match_batch(self,query_records: list[dict],id_field: str,field_map: dict,top_k: int = SEARCH_TOP_K,) -> list[MatchResult]:
        """Ejecuta el pipeline sobre un lote de registros query."""
        results = []
        total = len(query_records)
        for i, rec in enumerate(query_records):
            qid = str(rec.get(id_field, i))
            result = self.match_one(rec, qid, field_map, top_k)
            results.append(result)
            if (i + 1) % 10 == 0:
                print(f"  Procesados {i+1}/{total}...")
        return results