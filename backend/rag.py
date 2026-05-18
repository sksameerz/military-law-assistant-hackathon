import json
import numpy as np
import fitz
import re
from pathlib import Path
from sentence_transformers import SentenceTransformer
from config import PDF_DIR, INDEX_DIR, SBERT_MODEL, RETRIEVAL_TOP_K

VECTORS_FILE = INDEX_DIR / "vectors.npy"
CHUNKS_FILE = INDEX_DIR / "chunks.json"

def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    return text.strip()

# Global cache for performance
_model_cache = None
_vectors_cache = None
_chunks_cache = None

def get_embedder():
    global _model_cache
    if _model_cache is None:
        print(f"Loading SBERT model: {SBERT_MODEL}...")
        _model_cache = SentenceTransformer(SBERT_MODEL)
    return _model_cache

def get_index_data():
    global _vectors_cache, _chunks_cache
    if _vectors_cache is None or _chunks_cache is None:
        if not VECTORS_FILE.exists() or not CHUNKS_FILE.exists():
            return None, None
        print("Loading embedding index into memory...")
        _vectors_cache = np.load(str(VECTORS_FILE))
        _chunks_cache = json.loads(CHUNKS_FILE.read_text())
    return _vectors_cache, _chunks_cache

def ingest_pdfs():
    print("Starting PDF ingestion...")
    chunks = []
    
    for pdf_path in PDF_DIR.glob("*.pdf"):
        doc = fitz.open(str(pdf_path))
        current_chunk = []
        word_count = 0
        
        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text("text")
            if not text: continue
            
            words = text.split()
            current_chunk.extend(words)
            word_count += len(words)
            
            # Create ~300 word chunks
            if word_count > 300:
                chunk_text = clean_text(" ".join(current_chunk))
                chunks.append({
                    "id": f"{pdf_path.name}_{page_num}",
                    "text": chunk_text,
                    "meta": {"source": pdf_path.name, "page": page_num + 1}
                })
                # Keep 50 words overlap
                current_chunk = current_chunk[-50:]
                word_count = len(current_chunk)
                
    if not chunks:
        print("No texts found in PDFs.")
        return False
        
    print(f"Embedding {len(chunks)} chunks...")
    embedder = SentenceTransformer(SBERT_MODEL)
    vectors = embedder.encode([c["text"] for c in chunks], convert_to_numpy=True, show_progress_bar=True)
    
    # Normalize for cosine similarity
    norms = np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-12
    vectors = vectors / norms
    
    np.save(str(VECTORS_FILE), vectors)
    CHUNKS_FILE.write_text(json.dumps(chunks))
    print("Ingestion complete.")
    return True

def retrieve(query: str, top_k: int = RETRIEVAL_TOP_K) -> list:
    vectors, chunks = get_index_data()
    if vectors is None or chunks is None:
        return []
        
    embedder = get_embedder()
    
    q_vec = embedder.encode([query], convert_to_numpy=True)[0]
    q_vec = q_vec / (np.linalg.norm(q_vec) + 1e-12)
    
    sims = vectors @ q_vec
    top_indices = np.argsort(-sims)[:top_k]
    
    results = []
    for idx in top_indices:
        results.append(chunks[int(idx)])
        
    return results

def get_context_string(results: list) -> str:
    parts = []
    for r in results:
        parts.append(f"[Source: {r['meta']['source']}, Page: {r['meta']['page']}, Chunk: {r['id']}]\n{r['text']}")
    return "\n\n".join(parts)
