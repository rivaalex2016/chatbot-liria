import os
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from qdrant_client.http.models import PayloadSchemaType

load_dotenv()

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None

CHAT_COLLECTION = "chat_history"

def main():
    client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)

    print("📌 Creando índices de payload...")

    client.create_payload_index(
        collection_name=CHAT_COLLECTION,
        field_name="session_id",
        field_schema=PayloadSchemaType.KEYWORD
    )

    client.create_payload_index(
        collection_name=CHAT_COLLECTION,
        field_name="role",
        field_schema=PayloadSchemaType.KEYWORD
    )

    client.create_payload_index(
        collection_name=CHAT_COLLECTION,
        field_name="ts",
        field_schema=PayloadSchemaType.KEYWORD
    )

    print("✅ Índices creados correctamente")

if __name__ == "__main__":
    main()
