import chromadb, time
from pypdf import PdfReader

client = chromadb.PersistentClient(path="./chroma_db")
collection = client.get_collection(name="company_docs")

reader = PdfReader("company.pdf")
full_text = ""
for p in reader.pages:
    full_text += (p.extract_text() or "") + "\n"
print(f"Full document length: {len(full_text)} chars, Pages: {len(reader.pages)}")

def rag_answer(query):
    res = collection.query(query_texts=[query], n_results=3)
    score = res["distances"][0][0]
    page = res["metadatas"][0][0]["page"]
    if score > 1.25:
        return "I don't know.", score, page, "Retrieval Failure"
    ans = res["documents"][0][0][:120].replace("\n"," ")
    return f"{ans} (Source: page {page})", score, page, "Generation Failure"

# --- 10 Weak Questions ---
questions = [
    "How many casual leaves per year?",
    "What is the CEO's favourite food?",
    "What is this document about?",
    "What is dummy?",
    "What is the salary?",
    "What is in this PDF?",
    "Who is the manager?",
    "What is the office address?",
    "How many pages are there?",
    "What is the text in the document?",
]

print("\nQuestion | What went wrong | Type | Fix")
for q in questions:
    ans, score, page, typ = rag_answer(q)
    if typ == "Retrieval Failure":
        wrong = f"Right chunk illa, score {score:.2f} high"
        fix = "Chunk size maathu / Query rewrite pannu"
    else:
        wrong = f"Chunk vandhuchu page {page} aana answer weak"
        fix = "Prompt maathu, innum strict ah sollu"
    print(f"{q} | {wrong} | {typ} | {fix}")

# --- Full Document vs RAG Compare ---
print("\n--- Full Doc vs RAG ---")
test_qs = questions[:5]
for q in test_qs:
    # Full doc time
    s = time.time()
    _ = full_text[:2000]  # full doc anupura maari
    full_time = time.time() - s
    # RAG time
    s = time.time()
    rag_answer(q)
    rag_time = time.time() - s
    print(f"Q: {q}")
    print(f"  Full Doc: {len(full_text)} chars anuppanum, time {full_time:.4f}s, cost high")
    print(f"  RAG: 3 chunks mattum, time {rag_time:.4f}s, cost low\n")

print("Rule: <20 pages, 1-2 questions na Full Doc ok. 5+ questions / periya doc na RAG dhaan use pannu!")
print("Task 4 Done!")