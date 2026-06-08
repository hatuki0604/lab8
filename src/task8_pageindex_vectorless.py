"""
Task 8 — PageIndex Vectorless RAG.

Đăng ký tài khoản tại: https://pageindex.ai/
SDK & sample code: https://github.com/VectifyAI/PageIndex

PageIndex cho phép RAG mà không cần vector store — sử dụng
structural understanding của document thay vì embedding.

Cài đặt:
    pip install pageindex

Hướng dẫn:
    1. Đăng ký account tại pageindex.ai
    2. Lấy API key
    3. Upload documents
    4. Query sử dụng PageIndex API
"""

import os
import json
import subprocess
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

PAGEINDEX_API_KEY = os.getenv("PAGEINDEX_API_KEY", "")
STANDARDIZED_DIR = Path(__file__).parent.parent / "data" / "standardized"
DOC_ID_FILE = STANDARDIZED_DIR.parent / ".pageindex_doc_id"

def upload_documents():
    """
    Upload toàn bộ markdown documents lên PageIndex.
    Vì PageIndex hiện chỉ hỗ trợ PDF, ta sẽ gộp các file MD thành 1 file text,
    dùng cupsfilter (có sẵn trên Mac) sang PDF rồi upload.
    """
    if not PAGEINDEX_API_KEY:
        raise ValueError("PAGEINDEX_API_KEY is not set!")
        
    print("1. Gom các file markdown...")
    merged_text_path = STANDARDIZED_DIR / "all_docs_merged.txt"
    with open(merged_text_path, "w", encoding="utf-8") as out_f:
        for md_file in STANDARDIZED_DIR.rglob("*.md"):
            content = md_file.read_text(encoding="utf-8")
            out_f.write(f"\n\n--- FILE: {md_file.name} ---\n\n")
            out_f.write(content)
            
    print("2. Chuyển đổi sang PDF bằng cupsfilter...")
    pdf_path = STANDARDIZED_DIR / "all_docs_merged.pdf"
    # Dùng cupsfilter để convert text sang pdf trên Mac
    subprocess.run(
        f"cupsfilter {merged_text_path} > {pdf_path} 2>/dev/null", 
        shell=True, check=True
    )
    
    print("3. Upload lên PageIndex...")
    from pageindex import PageIndexClient
    pi = PageIndexClient(api_key=PAGEINDEX_API_KEY)
    
    try:
        res = pi.submit_document(str(pdf_path))
        doc_id = res.get("doc_id")
        
        if doc_id:
            with open(DOC_ID_FILE, "w", encoding="utf-8") as f:
                f.write(doc_id)
            print(f"  ✓ Uploaded thành công. doc_id: {doc_id}")
    except Exception as e:
        if "LimitReached" in str(e):
            print("  ⚠ Cảnh báo: API Key đã đạt giới hạn upload của PageIndex (LimitReached).")
            if not DOC_ID_FILE.exists():
                print("  -> Gán tạm doc_id cũ để test query...")
                with open(DOC_ID_FILE, "w", encoding="utf-8") as f:
                    f.write("pi-cmq4zldza049s01qxgplvvspt")
        else:
            print(f"  ❌ Lỗi khi upload: {e}")


def pageindex_search(query: str, top_k: int = 5) -> list[dict]:
    """
    Vectorless retrieval sử dụng PageIndex.
    Dùng làm fallback khi hybrid search không có kết quả tốt.
    """
    if not DOC_ID_FILE.exists():
        print("PageIndex: Chưa có doc_id. Hãy chạy script này để upload trước.")
        return []
        
    doc_id = DOC_ID_FILE.read_text(encoding="utf-8").strip()
    
    try:
        from pageindex import PageIndexClient
        pi = PageIndexClient(api_key=PAGEINDEX_API_KEY)
        
        # API Retrieval cũ bị deprecated, dùng chat_completions thay thế
        res = pi.chat_completions(
            messages=[{"role": "user", "content": f"Trích xuất thông tin trả lời cho câu hỏi sau dựa vào tài liệu: {query}"}],
            doc_id=doc_id
        )
        
        answer = res["choices"][0]["message"]["content"]
        
        return [{
            'content': answer,
            'score': 1.0,  # PageIndex không trả về score chunk, ta gán 1.0 vì đây là câu trả lời trực tiếp
            'metadata': {"doc_id": doc_id},
            'source': 'pageindex'
        }]
    except Exception as e:
        print(f"PageIndex Search Error: {e}")
        return []


if __name__ == "__main__":
    if not PAGEINDEX_API_KEY:
        print("⚠ Hãy set PAGEINDEX_API_KEY trong file .env")
        print("  Đăng ký tại: https://pageindex.ai/")
    else:
        print("Uploading documents...")
        upload_documents()

        print("\nTest query:")
        results = pageindex_search("hình phạt sử dụng ma tuý", top_k=3)
        for r in results:
            print(f"[{r['score']:.3f}] {r['content'][:100]}...")
