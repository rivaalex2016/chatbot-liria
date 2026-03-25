import os
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.http.models import VectorParams, Distance

load_dotenv()

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None

CHAT_COLLECTION = "chat_history"
VECTOR_SIZE = 384  

def main():
    client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)

    existing = [c.name for c in client.get_collections().collections]
    if CHAT_COLLECTION in existing:
        print(f"✅ La colección '{CHAT_COLLECTION}' ya existe.")
        return

    client.create_collection(
        collection_name=CHAT_COLLECTION,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
    )

    print(f"✅ Colección '{CHAT_COLLECTION}' creada con size={VECTOR_SIZE} distance=Cosine")

if __name__ == "__main__":
    main()
