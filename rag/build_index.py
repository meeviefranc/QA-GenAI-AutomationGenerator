import os
from dotenv import load_dotenv
from langchain_voyageai import VoyageAIEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_community.document_loaders import TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

load_dotenv()

EXAMPLES_DIR = "./examples"
INDEX_PATH = "./rag/faiss_voyage_index"
VOYAGE_API_KEY = os.getenv("VOYAGE_API_KEY")

if not VOYAGE_API_KEY:
    raise RuntimeError("VOYAGE_API_KEY not set in .env file")

# Load all .txt files from examples/
docs = []
for filename in os.listdir(EXAMPLES_DIR):
    if filename.endswith(".txt"):
        loader = TextLoader(os.path.join(EXAMPLES_DIR, filename))
        docs.extend(loader.load())

# Split documents
splitter = RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)
chunks = splitter.split_documents(docs)

print(f"Building index from {len(chunks)} chunks...")

embeddings = VoyageAIEmbeddings(
    model="voyage-3-lite",
    voyage_api_key=VOYAGE_API_KEY
)

vectorstore = FAISS.from_documents(chunks, embeddings)
vectorstore.save_local(INDEX_PATH)

print(f"Index saved to {INDEX_PATH}")
