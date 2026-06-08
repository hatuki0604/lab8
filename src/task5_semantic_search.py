"""
Task 5 — Semantic Search Module.

Viết module tìm kiếm ngữ nghĩa (dense retrieval) trên vector store.

Yêu cầu:
    - Input: query string + top_k
    - Output: danh sách chunks có score, sorted descending
    - Phải tương thích với embedding model và vector store ở Task 4
"""


def semantic_search(query: str, top_k: int = 10) -> list[dict]:
    """
    Tìm kiếm ngữ nghĩa sử dụng vector similarity.

    Args:
        query: Câu truy vấn
        top_k: Số lượng kết quả tối đa

    Returns:
        List of {
            'content': str,      # Nội dung chunk
            'score': float,      # Cosine similarity score
            'metadata': dict     # source, doc_type, chunk_index
        }
        Sorted by score descending.
    """
    from pathlib import Path
    import json
    import chromadb
    from sentence_transformers import SentenceTransformer
    
    # 1. Embed query
    model_name = "sentence-transformers/all-MiniLM-L6-v2"
    model = SentenceTransformer(model_name)
    query_embedding = model.encode(query).tolist()
    
    # 2. Kết nối tới ChromaDB
    chroma_path = Path(__file__).parent.parent / "data" / "chroma_db"
    
    try:
        client = chromadb.PersistentClient(path=str(chroma_path))
        collection = client.get_collection(name="DrugLawDocs")
        
        # 3. Query
        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            include=["documents", "metadatas", "distances"]
        )
        
        output = []
        if results["documents"] and len(results["documents"]) > 0:
            docs = results["documents"][0]
            metadatas = results["metadatas"][0]
            distances = results["distances"][0]
            
            for doc, meta, dist in zip(docs, metadatas, distances):
                output.append({
                    "content": doc,
                    "score": 1.0 - dist,  # Vì hnsw:space = cosine -> distance là cosine distance
                    "metadata": meta
                })
        return output

    except Exception as e:
        print(f"⚠ Lỗi truy vấn ChromaDB: {e}")
        print("  Sử dụng fallback tìm kiếm chay từ local_vectorstore.json...")
        
        # Fallback offline
        local_db_path = Path(__file__).parent.parent / "data" / "local_vectorstore.json"
        if not local_db_path.exists():
            print("  Không tìm thấy offline database.")
            return []
            
        with open(local_db_path, "r", encoding="utf-8") as f:
            chunks = json.load(f)
            
        # Tính cosine similarity thủ công
        import numpy as np
        from numpy.linalg import norm
        
        q_emb = np.array(query_embedding)
        scored_chunks = []
        for c in chunks:
            c_emb = np.array(c["embedding"])
            sim = np.dot(q_emb, c_emb) / (norm(q_emb) * norm(c_emb))
            scored_chunks.append({
                "content": c["content"],
                "score": float(sim),
                "metadata": c["metadata"]
            })
            
        scored_chunks.sort(key=lambda x: x["score"], reverse=True)
        return scored_chunks[:top_k]


if __name__ == "__main__":
    # Test
    results = semantic_search("hình phạt cho tội tàng trữ ma tuý", top_k=5)
    for r in results:
        print(f"[{r['score']:.3f}] {r['content'][:100]}...")
