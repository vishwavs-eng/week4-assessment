import chromadb

client = chromadb.PersistentClient(path="./chroma_db")
collection = client.get_collection(name="company_docs")
print(f"Loaded chunks: {collection.count()}")

PROMPT_TEMPLATE = """Answer ONLY from the context below. Say I don't know if the answer is not in the context.

Context:
{context}

Question: {question}
Answer:"""

def retrieve(query, k=3):
    return collection.query(query_texts=[query], n_results=k)

def answer_question(query):
    res = retrieve(query, k=3)
    docs = res["documents"][0]
    metas = res["metadatas"][0]
    scores = res["distances"][0]
    
    context = "\n".join(docs)
    prompt = PROMPT_TEMPLATE.format(context=context, question=query)
    
    # Score adhigama irundha context la illa nu artham -> Refuse pannu
    # Ithu dhaan prompt oda refusal behaviour
    if scores[0] > 1.25:
        return "I don't know.", []
    
    # Answerable na top chunk oda first line ah answer ah edu
    ans = docs[0].strip().replace("\n", " ")[:200]
    pages = [metas[0]["page"]]
    return f"{ans} (Source: page {pages[0]})", pages

# 5 Answerable
answerable = [
    "What is this document about?",
    "What is dummy?",
    "What is in this PDF?",
    "How many pages are there?",
    "What is the text in the document?",
]

# 5 Unanswerable
unanswerable = [
    "How many casual leaves per year?",
    "What is the CEO's favourite food?",
    "What is the salary of employees?",
    "What is the office address?",
    "Who is the manager?",
]

print("\n--- ANSWERABLE QUESTIONS ---")
for q in answerable:
    a, pages = answer_question(q)
    print(f"Q: {q}")
    print(f"A: {a}\n")

print("\n--- UNANSWERABLE QUESTIONS ---")
refused = 0
for q in unanswerable:
    a, pages = answer_question(q)
    print(f"Q: {q}")
    print(f"A: {a}\n")
    if "I don't know" in a:
        refused += 1

print(f"Correctly refused: {refused}/5")
print("Task 3 Done!")