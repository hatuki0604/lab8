"""
Task 4 — Chunking & Indexing vào Vector Store.

Hướng dẫn:
    1. Đọc toàn bộ markdown files từ data/standardized/
    2. Chọn 1 chunking strategy (giải thích lý do)
    3. Chọn 1 embedding model (giải thích lý do)
    4. Index vào vector store (Weaviate khuyến cáo)

Chunking options (langchain-text-splitters):
    - RecursiveCharacterTextSplitter: an toàn, phổ biến
    - MarkdownHeaderTextSplitter: tốt cho file có heading
    - SemanticChunker: dùng embedding để tách (nâng cao)

Embedding model options:
    - sentence-transformers/all-MiniLM-L6-v2 (384 dim, nhẹ)
    - BAAI/bge-m3 (1024 dim, multilingual, tốt cho tiếng Việt)
    - OpenAI text-embedding-3-small (1536 dim, API)

Vector store options:
    - Weaviate (khuyến cáo: hỗ trợ hybrid search built-in)
    - ChromaDB (đơn giản, local)
    - FAISS (chỉ dense search)

Cài đặt:
    pip install langchain-text-splitters sentence-transformers weaviate-client
"""

from pathlib import Path

STANDARDIZED_DIR = Path(__file__).parent.parent / "data" / "standardized"


# =============================================================================
# CONFIGURATION — Giải thích lựa chọn của bạn trong comment
# =============================================================================

# Chọn chunking strategy: RecursiveCharacterTextSplitter để phân chia văn bản
# theo cấu trúc đoạn/câu một cách tự nhiên mà không làm mất thông tin ngữ cảnh.
CHUNK_SIZE = 500        # 500 ký tự là kích thước vừa đủ để giữ trọn vẹn ý nghĩa của một điều khoản luật hoặc đoạn tin ngắn.
CHUNK_OVERLAP = 50      # 50 ký tự gối đầu giúp duy trì mối liên kết ngữ cảnh giữa các đoạn liền kề khi tìm kiếm ngữ nghĩa.
CHUNKING_METHOD = "recursive"

# Chọn embedding model: sentence-transformers/all-MiniLM-L6-v2 vì model này
# rất nhẹ, dễ cài đặt chạy local mà không bị treo tải nặng (như bge-m3).
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIM = 384

# Chọn vector store: ChromaDB làm kho lưu trữ vector (chạy local, không cần server).
VECTOR_STORE = "chromadb"


# =============================================================================
# IMPLEMENTATION
# =============================================================================

def load_documents() -> list[dict]:
    """
    Đọc toàn bộ markdown files từ data/standardized/.

    Returns:
        List of {'content': str, 'metadata': {'source': str, 'type': str}}
    """
    documents = []
    for md_file in STANDARDIZED_DIR.rglob("*.md"):
        content = md_file.read_text(encoding="utf-8")
        doc_type = "legal" if "legal" in str(md_file) else "news"
        documents.append({
            "content": content,
            "metadata": {"source": md_file.name, "type": doc_type}
        })
    return documents


def chunk_documents(documents: list[dict]) -> list[dict]:
    """
    Chunk documents theo strategy đã chọn.

    Returns:
        List of {'content': str, 'metadata': dict} — mỗi item là 1 chunk
    """
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""]
    )
    chunks = []
    for doc in documents:
        splits = splitter.split_text(doc["content"])
        for i, chunk_text in enumerate(splits):
            chunks.append({
                "content": chunk_text,
                "metadata": {**doc["metadata"], "chunk_index": i}
            })
    return chunks


def embed_chunks(chunks: list[dict]) -> list[dict]:
    """
    Embed toàn bộ chunks bằng model đã chọn.

    Returns:
        Mỗi chunk dict được thêm key 'embedding': list[float]
    """
    from sentence_transformers import SentenceTransformer
    
    print(f"Loading embedding model: {EMBEDDING_MODEL}...")
    model = SentenceTransformer(EMBEDDING_MODEL)
    texts = [c["content"] for c in chunks]
    print(f"Embedding {len(chunks)} chunks, this might take a few moments...")
    embeddings = model.encode(texts, show_progress_bar=True)
    for chunk, emb in zip(chunks, embeddings):
        chunk["embedding"] = emb.tolist()
    return chunks


def index_to_vectorstore(chunks: list[dict]):
    """
    Lưu chunks vào vector store đã chọn.
    """
    import json
    from pathlib import Path
    
    # Save a copy to local JSON as offline fallback database
    local_db_path = Path(__file__).parent.parent / "data" / "local_vectorstore.json"
    local_db_path.parent.mkdir(parents=True, exist_ok=True)
    serializable_chunks = []
    for c in chunks:
        serializable_chunks.append({
            "content": c["content"],
            "metadata": c["metadata"],
            "embedding": c["embedding"]
        })
    local_db_path.write_text(json.dumps(serializable_chunks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✓ Saved {len(chunks)} chunks locally to {local_db_path} for offline fallback")
    
    if VECTOR_STORE == "chromadb":
       
        import chromadb
        
        try:
            # Khởi tạo ChromaDB client lưu vào thư mục data/chroma_db
            chroma_path = Path(__file__).parent.parent / "data" / "chroma_db"
            client = chromadb.PersistentClient(path=str(chroma_path))
            
            # Xóa collection cũ nếu tồn tại và tạo mới
            collection_name = "DrugLawDocs"
            try:
                client.delete_collection(name=collection_name)
            except Exception:
                pass # Bỏ qua nếu collection chưa tồn tại
                
            collection = client.create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"}
            )
            
            # Chuẩn bị dữ liệu insert
            ids = [f"chunk_{i}" for i in range(len(chunks))]
            texts = [c["content"] for c in chunks]
            metadatas = [{"source": c["metadata"].get("source", "Unknown"), 
                          "type": c["metadata"].get("type", "Unknown")} for c in chunks]
            embeddings = [c["embedding"] for c in chunks]
            
            # Thêm vào collection
            collection.add(
                documents=texts,
                embeddings=embeddings,
                metadatas=metadatas,
                ids=ids
            )
            print(f"✓ Successfully indexed to local ChromaDB at {chroma_path}!")
            
        except Exception as e:
            print(f"⚠ Could not connect to ChromaDB: {e}")
            print("  Falling back to offline search (using local_vectorstore.json).")


def run_pipeline():
    """Chạy toàn bộ pipeline: load → chunk → embed → index."""
    print("=" * 50)
    print("Task 4: Chunking & Indexing")
    print(f"  Chunking: {CHUNKING_METHOD} (size={CHUNK_SIZE}, overlap={CHUNK_OVERLAP})")
    print(f"  Embedding: {EMBEDDING_MODEL} (dim={EMBEDDING_DIM})")
    print(f"  Vector Store: {VECTOR_STORE}")
    print("=" * 50)

    docs = load_documents()
    print(f"\n✓ Loaded {len(docs)} documents")

    chunks = chunk_documents(docs)
    print(f"✓ Created {len(chunks)} chunks")

    chunks = embed_chunks(chunks)
    print(f"✓ Embedded {len(chunks)} chunks")

    index_to_vectorstore(chunks)
    print("✓ Indexed to vector store")


if __name__ == "__main__":
    run_pipeline()
