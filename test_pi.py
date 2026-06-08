import os
from dotenv import load_dotenv
from pageindex import PageIndexClient

load_dotenv()
pi = PageIndexClient(api_key=os.getenv("PAGEINDEX_API_KEY"))
res = pi.chat_completions(
    messages=[{"role": "user", "content": "What is this document about?"}],
    doc_id="pi-cmq4zldza049s01qxgplvvspt"
)
print("Chat:", res)
