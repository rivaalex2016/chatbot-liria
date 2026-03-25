import os
import uuid
from datetime import datetime, timezone
from dotenv import load_dotenv

from qdrant_client import QdrantClient
from qdrant_client.http.models import Filter, FieldCondition, MatchValue
from sentence_transformers import SentenceTransformer

load_dotenv()

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None

CHAT_COLLECTION = "chat_history"
EMBED_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"

client = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
embedder = SentenceTransformer(EMBED_MODEL_NAME)

def embed(text: str) -> list[float]:
    return embedder.encode(text, normalize_embeddings=True).tolist()

def add_message(session_id: str, role: str, content: str):
    point_id = str(uuid.uuid4())
    vector = embed(content)

    payload = {
        "session_id": session_id,
        "role": role,
        "content": content,
        "ts": datetime.now(timezone.utc).isoformat(),
    }

    client.upsert(
        collection_name=CHAT_COLLECTION,
        points=[{
            "id": point_id,
            "vector": vector,
            "payload": payload
        }]
    )

def get_recent_messages(session_id: str, limit: int = 12):
    filt = Filter(
        must=[FieldCondition(key="session_id", match=MatchValue(value=session_id))]
    )

    points, _ = client.scroll(
        collection_name=CHAT_COLLECTION,
        scroll_filter=filt,
        limit=200,
        with_payload=True,
        with_vectors=False,
    )

    msgs = []
    for p in points:
        pl = p.payload or {}
        if pl.get("role") in ("user", "assistant") and "content" in pl:
            msgs.append(pl)

    msgs.sort(key=lambda x: x.get("ts", ""))
    return msgs[-limit:]

def set_session_state(session_id: str, state: dict):
    if not isinstance(state, dict):
        return

    payload = {
        "session_id": session_id,
        "role": "state",
        "state": state,
        "ts": datetime.now(timezone.utc).isoformat(),
    }

    client.upsert(
        collection_name=CHAT_COLLECTION,
        points=[{
            "id": str(uuid.uuid4()),
            "vector": [0.0] * embedder.get_sentence_embedding_dimension(),
            "payload": payload
        }]
    )

def get_session_state(session_id: str) -> dict:
    filt = Filter(
        must=[
            FieldCondition(key="session_id", match=MatchValue(value=session_id)),
            FieldCondition(key="role", match=MatchValue(value="state")),
        ]
    )

    points, _ = client.scroll(
        collection_name=CHAT_COLLECTION,
        scroll_filter=filt,
        limit=50,
        with_payload=True,
        with_vectors=False,
    )

    if not points:
        return {}

    points.sort(key=lambda p: (p.payload or {}).get("ts", ""))
    payload = points[-1].payload or {}
    state = payload.get("state", {}) or {}
    return state if isinstance(state, dict) else {}
