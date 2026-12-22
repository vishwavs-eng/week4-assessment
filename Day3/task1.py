from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

# 1. Load PDF
loader = PyPDFLoader("company.pdf")
pages = loader.load()
print(f"Pages: {len(pages)}")

# 2. Chunk - 512 / 50
splitter_512 = RecursiveCharacterTextSplitter(chunk_size=512, chunk_overlap=50)
chunks_512 = splitter_512.split_documents(pages)
print(f"Chunks (512/50): {len(chunks_512)}")

# 3. 3 Sample chunks
print("\n--- 3 Sample Chunks ---")
for i, chunk in enumerate(chunks_512[:3]):
    print(f"\nChunk {i+1} | Page: {chunk.metadata.get('page')}")
    print(chunk.page_content[:300])

# 4. Experiment
splitter_256 = RecursiveCharacterTextSplitter(chunk_size=256, chunk_overlap=50)
chunks_256 = splitter_256.split_documents(pages)
print(f"\nChunks (256/50): {len(chunks_256)}")

splitter_1024 = RecursiveCharacterTextSplitter(chunk_size=1024, chunk_overlap=50)
chunks_1024 = splitter_1024.split_documents(pages)
print(f"Chunks (1024/50): {len(chunks_1024)}")

# 5. Overlap
print("\n--- About Overlap ---")
print("1. Overlap na, next chunk oda start la pazhaya chunk oda last 50 characters thirumba varum.")
print("2. Idhu important because oru sentence naduvula chunk cut aana, context miss aagama irukum.")
print("3. Overlap illana, RAG ku mukkiyamana information rendu chunk naduvula tholanjidum.")