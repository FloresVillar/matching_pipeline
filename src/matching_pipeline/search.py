"""
Paso SEARCH: Genera embeddings de registros y busca vecinos mas cercanos con FAISS.
"""

import numpy as np
import faiss

#_candidate_text = ["aerospace_engineer, boeing, portland_oregon, wing_design, dog_owner", # candidato 0 "software_engineer, austin_texas, go_rust, rock_climbing, ...",# candidato 1 "nurse, miami_florida, ironman, catolica, ...", # candidato 2    ...                                                                      # hasta N candidatos]

def search_build_embeddings(_candidate_text: list[str]) -> np.ndarray:  
    """Genera embeddings para una lista de registros de texto.
    Args:
        records: Lista de descripciones en texto.
    Returns:
        Array numpy de shape (len(records), embedding_dim).
    """
    from .llm import gemini_embed

    embeddings = []
    batch_size = 100                                        # Si hay 250 candidatos:
    for i in range(0, len(_candidate_text), batch_size):    #i=0:    batch = _candidate_text[0:100]     # 100 perfiles completos → gemini_embed()
        batch = _candidate_text[i : i + batch_size]         #i=100:  batch = _candidate_text[100:200]   # otros 100 perfiles → gemini_embed()                   
        embeddings.extend(gemini_embed(batch))              #i=200:  batch = _candidate_text[200:250]   # ultimos 50 perfiles → gemini_embed()
    return np.array(embeddings, dtype=np.float32)           #[[0.023, -0.451, 0.789, ..., 0.312],[-0.312, 0.098, 0.556, ..., 0.145],[0.667, 0.001, -0.234, ..., -0.598]]



def search_build_faiss_index(embeddings: np.ndarray) -> faiss.IndexFlatIP:  
    """Construye un indice FAISS para busqueda por producto interno (coseno).
    Normaliza los vectores para que producto interno = similitud coseno.
    """
    norms = np.linalg.norm(embeddings, axis=1, keepdims=True)
    norms[norms == 0] = 1.0                 #fila 0: [0.023, -0.451, ..., 0.312]  →  norma ≈ 1.5  →  /1.5  →  vector unitario
    normalized = embeddings / norms         #fila 1: [-0.312, 0.098, ..., 0.145]  →  norma ≈ 1.2  →  /1.2  →  vector unitario
    dim = normalized.shape[1]               #fila 2 : [...]
    index = faiss.IndexFlatIP(dim)          # constructor(3072)
    index.add(normalized)                   # almacena los N(3) vectores, es una matriz con azucar
    return index


def search_nearest(query_embedding: np.ndarray,faiss_index: faiss.IndexFlatIP,top_k: int = 15,) -> tuple[np.ndarray, np.ndarray]:
    """Busca en el indice FAISS los candidatos mas cercanos.
    Args:
        query_embedding: Array numpy 1D (dim,).
        faiss_index: Indice FAISS con vectores candidatos normalizados.
        top_k: Numero de candidatos a devolver.
    Returns:
        (distancias, indices): similitudes coseno e indices de candidatos.
    """ #np.array([0.023, -0.451, 0.789, ...])   # shape (3072,)
    query = query_embedding.reshape(1, -1).astype(np.float32)  #(1, 3072) — FAISS espera batch
    norm = np.linalg.norm(query)
    if norm > 0:
        query = query / norm
    distances, indices = faiss_index.search(query, min(top_k, faiss_index.ntotal)) #query . v_i para los N candidatos
    return distances[0], indices[0]                                                 ## → distances: [[0.87, 0.76, 0.65, 0.54, ...]]  ← batch (1, 15)
                                                                                    ## → indices:   [[  1,    3,    7,   12, ...]]