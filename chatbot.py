import os
import re
from dotenv import load_dotenv
from qdrant_client import QdrantClient
from openai import OpenAI
import google.generativeai as genai
import numpy as np
from sentence_transformers import SentenceTransformer

try:
    from google import genai as genai_new
except Exception:
    genai_new = None

from step2_chat_history_io import add_message, get_recent_messages, set_session_state, get_session_state
from rag_pipeline import RAGPipeline

from flask import Flask, send_from_directory, request, redirect, abort
from werkzeug.utils import safe_join

load_dotenv()

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY") or None
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")

UPLOADS_DIR = os.getenv("UPLOADS_DIR", r"C:\Users\jdgavilanes\Desktop\uploads")

DOC_COLLECTION = "documents_v3"
CHAT_COLLECTION = "chat_history"

EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-mpnet-base-v2"
embedder = SentenceTransformer(EMBED_MODEL)
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
GPT_MODEL = "gpt-5.2"

RETRIEVE_K = 120
TOP_K = 25

MAX_PER_FILE = 10
MAX_PER_PAGE = 3

qdrant = QdrantClient(url=QDRANT_URL, api_key=QDRANT_API_KEY)
openai = OpenAI(api_key=OPENAI_API_KEY)

deepseek = None
if DEEPSEEK_API_KEY:
    deepseek = OpenAI(api_key=DEEPSEEK_API_KEY, base_url="https://api.deepseek.com")

if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

OPENAI_MODEL_MAP = {
    "gpt-5.2-thinking": "gpt-5.2",
    "gpt-5.2-think": "gpt-5.2",
    "gpt-5-thinking": "gpt-5",
}

GEMINI_MODEL_MAP = {
    "gemini-1.5-pro": "gemini-2.5-pro",
    "gemini-1.5-flash": "gemini-2.5-flash",
}

DEEPSEEK_MODEL_MAP = {
    "deepseek-v3": "deepseek-chat",
}

rag = RAGPipeline(
    qdrant=qdrant,
    docs_collection=DOC_COLLECTION,
    embed_model=EMBED_MODEL,
    rerank_model=RERANK_MODEL,
)

PRONOUN_HINTS = [
    "él", "ella", "ellos", "ellas",
    "su", "sus", "suyo", "suya", "suyos", "suyas",
    "ese", "esa", "eso", "esos", "esas",
    "aquel", "aquella", "aquello",
    "este", "esta", "esto",
    "dime sus", "dime su", "cuáles son sus", "cuales son sus",
    "qué hace", "que hace", "sus funciones", "sus responsabilidades",
    "dime más", "dime mas", "continúa", "continua", "y eso", "y de eso",
]

DOC_CODE_RE = re.compile(r"\b[A-Z]{2,6}-\d{2,6}\b")

def needs_contextual_rewrite(question: str) -> bool:
    q = (question or "").strip().lower()
    if not q:
        return False
    if any(h in q for h in PRONOUN_HINTS):
        return True
    if len(q.split()) <= 3 and q.endswith("?"):
        return True
    return False

def _still_has_coreference(text: str) -> bool:
    t = (text or "").strip().lower()
    if not t:
        return True
    coref = ["él", "ella", "ellos", "ellas", "sus", "su ", "eso", "esa", "ese", "aquello", "esto"]
    return any(c in t for c in coref)

def _messages_to_text(messages: list) -> str:
    out = []
    for m in messages:
        role = (m.get("role") or "user").upper()
        content = m.get("content") or ""
        out.append(f"{role}:\n{content}\n")
    return "\n".join(out)

def _normalize_model(provider: str, model):
    if not model or not isinstance(model, str):
        return model
    model = model.strip()
    if not model:
        return None
    if provider == "openai":
        return OPENAI_MODEL_MAP.get(model, model)
    if provider == "gemini":
        return GEMINI_MODEL_MAP.get(model, model)
    if provider == "deepseek":
        return DEEPSEEK_MODEL_MAP.get(model, model)
    return model

def ask_llm(messages: list, provider: str = "deepseek", model: str = None) -> str:
    provider = (provider or "deepseek").lower()

    if provider == "gemini":
        model = model or "gemini-2.0-flash"
    elif provider == "deepseek":
        model = model or "deepseek-chat"
    else:
        provider = "openai"
        model = model or GPT_MODEL

    model = _normalize_model(provider, model)

    if provider == "openai":
        try:
            response = openai.responses.create(model=model, input=messages)
            return response.output_text or ""
        except Exception as e:
            try:
                response = openai.responses.create(model=GPT_MODEL, input=messages)
                return response.output_text or ""
            except Exception:
                return f"⚠️ Error OpenAI: {str(e)}"

    if provider == "deepseek":
        if not deepseek:
            return "⚠️ DeepSeek no está configurado (falta DEEPSEEK_API_KEY)."
        try:
            r = deepseek.chat.completions.create(model=model, messages=messages)
            return (r.choices[0].message.content or "").strip()
        except Exception as e:
            try:
                r = deepseek.chat.completions.create(model="deepseek-chat", messages=messages)
                return (r.choices[0].message.content or "").strip()
            except Exception:
                return f"⚠️ Error DeepSeek: {str(e)}"

    if provider == "gemini":
        if not GEMINI_API_KEY:
            return "⚠️ Gemini no está configurado (falta GEMINI_API_KEY)."

        prompt_text = _messages_to_text(messages)

        if genai_new:
            try:
                client = genai_new.Client(api_key=GEMINI_API_KEY)
                resp = client.models.generate_content(model=model, contents=prompt_text)
                return (getattr(resp, "text", "") or "").strip()
            except Exception:
                try:
                    resp = client.models.generate_content(model="gemini-2.0-flash", contents=prompt_text)
                    return (getattr(resp, "text", "") or "").strip()
                except Exception:
                    pass

        try:
            gm = genai.GenerativeModel(model)
            resp = gm.generate_content(prompt_text)
            return (getattr(resp, "text", "") or "").strip()
        except Exception as e:
            try:
                gm = genai.GenerativeModel("gemini-2.0-flash")
                resp = gm.generate_content(prompt_text)
                return (getattr(resp, "text", "") or "").strip()
            except Exception:
                return f"⚠️ Error Gemini: {str(e)}"

    return "⚠️ Provider no soportado."

def rewrite_question_with_history(question: str, history: list, provider: str = "openai", model: str = None) -> str:
    if not history:
        return question

    hist_lines = []
    for m in history[-10:]:
        role = (m.get("role") or "").lower()
        content = (m.get("content") or "").strip()
        if not content:
            continue
        if role == "user":
            hist_lines.append(f"USUARIO: {content}")
        else:
            hist_lines.append(f"ASISTENTE: {content}")

    hist_text = "\n".join(hist_lines).strip()
    if not hist_text:
        return question

    messages = [
        {
            "role": "system",
            "content": (
                "Tu tarea es REESCRIBIR la pregunta actual del usuario para que sea "
                "TOTALMENTE auto-contenida, resolviendo referencias como 'él', 'ella', "
                "'sus', 'eso', etc., usando SOLO el historial.\n"
                "Reglas:\n"
                "- Devuelve únicamente la pregunta reescrita.\n"
                "- No agregues explicación.\n"
                "- No inventes datos.\n"
                "- Si no puedes resolver la referencia con el historial, devuelve la pregunta original.\n"
            )
        },
        {
            "role": "user",
            "content": (
                f"HISTORIAL:\n{hist_text}\n\n"
                f"PREGUNTA ACTUAL:\n{question}\n\n"
                "PREGUNTA REESCRITA (auto-contenida):"
            )
        }
    ]

    out = ask_llm(messages, provider=provider, model=model) or ""
    out = out.strip()
    out = re.sub(r'^(pregunta\s*reescrita\s*:\s*)', '', out, flags=re.I).strip()
    out = out.strip('"\'')
    if not out or len(out) < 3:
        return question
    out = out.splitlines()[0].strip()
    return out or question

def _cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    a = a / (np.linalg.norm(a) + 1e-9)
    b = b / (np.linalg.norm(b) + 1e-9)
    return float(np.dot(a, b))

def is_topic_shift(question: str, history: list, last_k_user: int = 3, threshold: float = 0.45) -> bool:
    q = (question or "").strip()
    if not q or not history:
        return False

    if DOC_CODE_RE.search(q.upper()):
        return True

    user_msgs = [m.get("content", "").strip() for m in history if (m.get("role") or "").lower() == "user"]
    user_msgs = [t for t in user_msgs if t]
    if not user_msgs:
        return False

    recent = user_msgs[-last_k_user:]
    q_vec = embedder.encode(q, normalize_embeddings=True)

    sims = []
    for t in recent:
        t_vec = embedder.encode(t, normalize_embeddings=True)
        sims.append(float(np.dot(q_vec, t_vec)))

    max_sim = max(sims) if sims else 1.0
    return max_sim < threshold

def _pick_active_state_from_items(items: list) -> dict:
    if not items:
        return {}

    top = items[:10]
    def mode(values):
        values = [v for v in values if v is not None and str(v).strip() != ""]
        if not values:
            return None
        counts = {}
        for v in values:
            k = str(v)
            counts[k] = counts.get(k, 0) + 1
        return max(counts.items(), key=lambda x: x[1])[0]

    doc_code = mode([it.get("doc_code") for it in top])
    file_name = mode([it.get("file_name") for it in top])
    section = mode([it.get("section") for it in top])

    st = {}
    if doc_code:
        st["active_doc_code"] = doc_code
    if file_name:
        st["active_file_name"] = file_name
    if section:
        st["active_section"] = section
    return st

def build_prompt(question: str, context: str, state: dict, retrieval_question: str = None):
    system = {
        "role": "system",
        "content": (
            "Eres un asistente corporativo profesional y servicial.\n"
            "Dispones de un conjunto de fragmentos documentales.\n"
            "Tu tarea es responder la pregunta del usuario usando "
            "EXCLUSIVAMENTE la información contenida en esos fragmentos.\n\n"
            "Reglas estrictas:\n"
            "- No inventes información.\n"
            "- No asumas relaciones que no estén explícitas.\n"
            "- Si la respuesta no se puede determinar con claridad, dilo.\n"
            "- Cita los documentos usando el formato [archivo | pág. X].\n"
        )
    }

    rq = (retrieval_question or "").strip()
    extra = ""
    if rq and rq != (question or "").strip():
        extra = f"\n\nPregunta reescrita para resolver referencias:\n{rq}"

    s_bits = []
    if isinstance(state, dict):
        for k in ["active_doc_code", "active_file_name", "active_section"]:
            v = (state.get(k) or "").strip() if isinstance(state.get(k), str) else state.get(k)
            if v:
                s_bits.append(f"{k}={v}")
    state_hint = ""
    if s_bits:
        state_hint = "Contexto conversacional (solo para desambiguar, NO es fuente):\n" + ", ".join(s_bits) + "\n\n"

    messages = [system]
    messages.append({
        "role": "user",
        "content": (
            f"{state_hint}"
            "Fragmentos documentales disponibles:\n"
            f"{context}\n\n"
            f"Pregunta:\n{question}"
            f"{extra}"
        )
    })
    return messages

def chat(session_id: str, question: str, provider: str = "deepseek", model: str = None) -> str:
    history = get_recent_messages(session_id, limit=10)
    state = get_session_state(session_id) or {}

    shifted = is_topic_shift(question, history, last_k_user=3, threshold=0.45)

    retrieval_question = question

    if not shifted and needs_contextual_rewrite(question):
        rq = rewrite_question_with_history(question=question, history=history, provider=provider, model=model)
        if rq and rq.strip():
            retrieval_question = rq.strip()
        if _still_has_coreference(retrieval_question) and _still_has_coreference(question):
            retrieval_question = question

    explicit_doc_code = None
    m = DOC_CODE_RE.search((retrieval_question or "").upper())
    if m:
        explicit_doc_code = m.group(0)

    active_doc_code = (state.get("active_doc_code") or "").strip() if isinstance(state.get("active_doc_code"), str) else None
    use_doc_filter = (not shifted) and (not explicit_doc_code) and bool(active_doc_code) and needs_contextual_rewrite(question)

    if use_doc_filter:
        items = rag.retrieve(retrieval_question, limit=RETRIEVE_K, filters={"doc_code": active_doc_code})
        if len(items) < 8:
            items = rag.retrieve_with_routing(retrieval_question, limit=RETRIEVE_K)
    else:
        items = rag.retrieve_with_routing(retrieval_question, limit=RETRIEVE_K)

    items = rag.dedupe(items, max_per_file=MAX_PER_FILE, max_per_page=MAX_PER_PAGE)
    items = rag.rerank(retrieval_question, items, top_k=TOP_K)
    context = rag.build_context(items)

    new_state = {}
    if isinstance(state, dict):
        new_state.update(state)
    new_state.update(_pick_active_state_from_items(items))
    set_session_state(session_id, new_state)

    messages = build_prompt(question, context, new_state, retrieval_question=retrieval_question)
    answer = ask_llm(messages, provider=provider, model=model)

    add_message(session_id, "user", question)
    add_message(session_id, "assistant", answer)

    return answer

def create_app() -> Flask:
    app = Flask(__name__)

    @app.get("/uploads/<path:filename>")
    def serve_upload(filename):
        full = safe_join(UPLOADS_DIR, filename)
        if not full or not os.path.isfile(full):
            abort(404)
        return send_from_directory(UPLOADS_DIR, filename, as_attachment=False)

    @app.get("/api/source")
    def open_source():
        file = (request.args.get("file") or "").strip()
        page = (request.args.get("page") or "").strip()

        if not file:
            abort(400)
        full = safe_join(UPLOADS_DIR, file)
        if not full or not os.path.isfile(full):
            abort(404)
        anchor = ""
        if page.isdigit():
            anchor = f"#page={int(page)}"

        return redirect(f"/uploads/{file}{anchor}", code=302)

    return app

if __name__ == "__main__":
    app = create_app()
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=True)
