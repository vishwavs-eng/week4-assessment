import chromadb
from pypdf import PdfReader

# --- 1. PDF padichu chunks pannu (Task 1 maariye) ---
reader = PdfReader("company.pdf")
print(f"Pages: {len(reader.pages)}")

def chunk_text(text, chunk_size=512, overlap=50):
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start = end - overlap
    return chunks

all_chunks = []
metadatas = []
ids = []

for page_num, page in enumerate(reader.pages, start=1):
    text = page.extract_text() or ""
    chunks = chunk_text(text)
    for i, c in enumerate(chunks):
        if c.strip():
            all_chunks.append(c)
            metadatas.append({"source": "company.pdf", "page": page_num})
            ids.append(f"page{page_num}_chunk{i}")

print(f"Total chunks: {len(all_chunks)}")

# --- 2. Chroma la store pannu ---
client = chromadb.PersistentClient(path="./chroma_db")
collection = client.get_or_create_collection(name="company_docs")

if collection.count() == 0:
    print("Embedding pannitu store panren...")
    collection.add(documents=all_chunks, metadatas=metadatas, ids=ids)
    print("Store aayiduchu!")
else:
    print(f"Already {collection.count()} chunks iruku, re-embed panna maaten!")

print(f"Collection la total: {collection.count()}")

# --- 3. Retrieve function ---
def retrieve(query, k=3, source=None):
    where = {"source": source} if source else None
    results = collection.query(
        query_texts=[query],
        n_results=k,
        where=where
    )
    return results

# --- 4. 5 Questions test pannu ---
questions = [
    "What is this document about?",
    "What is dummy text?",
    "What is the main topic?",
    "Where is this used?",
    "What is PDF?"
]

for q in questions:
    print("\n" + "="*60)
    print(f"Question: {q}")
    res = retrieve(q, k=3)
    for i in range(len(res["documents"][0])):
        print(f"\n--- Top {i+1} | Page: {res['metadatas'][0][i]['page']} | Score: {res['distances'][0][i]:.4f}")
        print(res["documents"][0][i][:300])

# --- 5. Reload test (re-embed illama) ---
print("\n" + "="*60)
print("Reload test - marubadiyum load panren...")
client2 = chromadb.PersistentClient(path="./chroma_db")
collection2 = client2.get_collection(name="company_docs")
print(f"Reloaded! Total chunks: {collection2.count()}")
print("Task 2 Done!")