import os
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

load_dotenv()

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None

COLLECTION_DOCS = "documents_v3"
EMBED_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

def run_query(client: QdrantClient, collection: str, vector: list[float], limit: int = 5):
    """
    Compat: en algunas versiones es `query_points`, en otras `search`.
    Devuelve una lista de puntos con payload.
    """
    if hasattr(client, "query_points"):
        res = client.query_points(
            collection_name=collection,
            query=vector,
            limit=limit,
            with_payload=True,
        )
        return getattr(res, "points", res)

    if hasattr(client, "search"):
        return client.search(
            collection_name=collection,
            query_vector=vector,
            limit=limit,
            with_payload=True,
        )

    raise RuntimeError("Tu qdrant-client no soporta ni query_points ni search. Actualiza qdrant-client.")

def main():
    client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)

    info = client.get_collection(COLLECTION_DOCS)
    print("✅ Conectado a Qdrant")
    print("Colección:", COLLECTION_DOCS)
    print("Vector size:", info.config.params.vectors.size)
    print("Distance:", info.config.params.vectors.distance)

    model = SentenceTransformer(EMBED_MODEL_NAME)

    query = input("\nEscribe tu pregunta de prueba: ").strip()
    qvec = model.encode(query, normalize_embeddings=True).tolist()

    results = run_query(client, COLLECTION_DOCS, qvec, limit=5)

    print("\n🔎 Top resultados:")
    for i, r in enumerate(results, start=1):
        # compat: a veces es r.score, a veces r.score no está; en query_points suele ser r.score
        score = getattr(r, "score", None)
        payload = getattr(r, "payload", None) or {}

        text = payload.get("text", "")
        file_name = payload.get("file_name", "")
        page = payload.get("page", "")
        chunk_index = payload.get("chunk_index", "")

        preview = (text[:240] + "…") if len(text) > 240 else text

        score_str = f"{score:.4f}" if isinstance(score, (int, float)) else "N/A"
        print(f"\n{i}) score={score_str} | file={file_name} | page={page} | chunk={chunk_index}")
        print(preview)

if __name__ == "__main__":
    main()
