"""
import os
import time
from flask import Flask, request, jsonify, send_from_directory, Response, stream_with_context, abort, redirect

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOADS_DIR = r"C:\Users\jdgavilanes\Desktop\uploads"

from chatbot import chat

app = Flask(__name__, static_folder=STATIC_DIR)


@app.get("/")
def root():
    return send_from_directory(STATIC_DIR, "index.html")


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/debug-static")
def debug_static():
    return {
        "BASE_DIR": BASE_DIR,
        "STATIC_DIR": STATIC_DIR,
        "static_exists": os.path.isdir(STATIC_DIR),
        "index_exists": os.path.isfile(os.path.join(STATIC_DIR, "index.html")),
        "styles_exists": os.path.isfile(os.path.join(STATIC_DIR, "styles.css")),
        "app_exists": os.path.isfile(os.path.join(STATIC_DIR, "app.js")),
        "UPLOADS_DIR": UPLOADS_DIR,
        "uploads_exists": os.path.isdir(UPLOADS_DIR),
    }


def _safe_filename(name: str) -> str:
    name = (name or "").replace("\\", "/")
    if "/" in name or name.startswith(".") or ".." in name:
        return ""
    return name


@app.get("/uploads/<path:filename>")
def serve_upload(filename):
    filename = _safe_filename(filename)
    if not filename:
        abort(400)

    full_path = os.path.join(UPLOADS_DIR, filename)
    if not os.path.isfile(full_path):
        abort(404)

    return send_from_directory(UPLOADS_DIR, filename, as_attachment=False)


@app.get("/api/source")
def api_source():
    file = _safe_filename(request.args.get("file", ""))
    page = (request.args.get("page", "") or "").strip()

    if not file:
        abort(400)

    full_path = os.path.join(UPLOADS_DIR, file)
    if not os.path.isfile(full_path):
        abort(404)

    url = f"/uploads/{file}"
    if page:
        url += f"#page={page}"

    return redirect(url, code=302)


@app.post("/api/chat")
def api_chat():
    data = request.get_json(force=True) or {}
    session_id = (data.get("session_id") or "session-demo-001").strip()
    message = (data.get("message") or "").strip()

    provider = (data.get("provider") or "openai").strip().lower()
    model = data.get("model") or None
    if isinstance(model, str):
        model = model.strip() or None

    if not message:
        return jsonify({"error": "Mensaje vacío"}), 400

    try:
        answer = chat(session_id, message, provider=provider, model=model)
        return jsonify({"answer": answer})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.post("/api/chat/stream")
def api_chat_stream():
    data = request.get_json(force=True) or {}
    session_id = (data.get("session_id") or "session-demo-001").strip()
    message = (data.get("message") or "").strip()
    provider = (data.get("provider") or "openai").strip().lower()
    model = data.get("model") or None
    if isinstance(model, str):
        model = model.strip() or None

    if not message:
        return Response("Mensaje vacío", status=400, mimetype="text/plain")

    def generate():
        try:
            answer = chat(session_id, message, provider=provider, model=model)
            for token in answer.split(" "):
                yield token + " "
                time.sleep(0.02)
        except Exception as e:
            yield f"\n⚠️ Error: {str(e)}"

    return Response(stream_with_context(generate()), mimetype="text/plain")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
"""

import os
import time
from flask import Flask, request, jsonify, send_from_directory, Response, stream_with_context, abort, redirect
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
UPLOADS_DIR = os.path.join(BASE_DIR, "uploads")

os.makedirs(UPLOADS_DIR, exist_ok=True)

from chatbot import chat

app = Flask(__name__, static_folder=STATIC_DIR)


@app.get("/")
def root():
    return send_from_directory(STATIC_DIR, "index.html")


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/debug-static")
def debug_static():
    return {
        "BASE_DIR": BASE_DIR,
        "STATIC_DIR": STATIC_DIR,
        "static_exists": os.path.isdir(STATIC_DIR),
        "index_exists": os.path.isfile(os.path.join(STATIC_DIR, "index.html")),
        "styles_exists": os.path.isfile(os.path.join(STATIC_DIR, "styles.css")),
        "app_exists": os.path.isfile(os.path.join(STATIC_DIR, "app.js")),
        "UPLOADS_DIR": UPLOADS_DIR,
        "uploads_exists": os.path.isdir(UPLOADS_DIR),
    }


def _safe_filename(name: str) -> str:
    name = (name or "").replace("\\", "/")
    if "/" in name or name.startswith(".") or ".." in name:
        return ""
    return name


@app.get("/uploads/<path:filename>")
def serve_upload(filename):
    filename = _safe_filename(filename)
    if not filename:
        abort(400)

    full_path = os.path.join(UPLOADS_DIR, filename)
    if not os.path.isfile(full_path):
        abort(404)

    return send_from_directory(UPLOADS_DIR, filename, as_attachment=False)


@app.get("/api/source")
def api_source():
    file = _safe_filename(request.args.get("file", ""))
    page = (request.args.get("page", "") or "").strip()

    if not file:
        abort(400)

    full_path = os.path.join(UPLOADS_DIR, file)
    if not os.path.isfile(full_path):
        abort(404)

    url = f"/uploads/{file}"
    if page:
        url += f"#page={page}"

    return redirect(url, code=302)


@app.post("/api/chat")
def api_chat():
    data = request.get_json(force=True) or {}
    session_id = (data.get("session_id") or "session-demo-001").strip()
    message = (data.get("message") or "").strip()

    provider = (data.get("provider") or "openai").strip().lower()
    model = data.get("model") or None
    if isinstance(model, str):
        model = model.strip() or None

    if not message:
        return jsonify({"error": "Mensaje vacío"}), 400

    try:
        answer = chat(session_id, message, provider=provider, model=model)
        return jsonify({"answer": answer})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.post("/api/chat/stream")
def api_chat_stream():
    data = request.get_json(force=True) or {}
    session_id = (data.get("session_id") or "session-demo-001").strip()
    message = (data.get("message") or "").strip()
    provider = (data.get("provider") or "openai").strip().lower()
    model = data.get("model") or None
    if isinstance(model, str):
        model = model.strip() or None

    if not message:
        return Response("Mensaje vacío", status=400, mimetype="text/plain")

    def generate():
        try:
            answer = chat(session_id, message, provider=provider, model=model)
            for token in answer.split(" "):
                yield token + " "
                time.sleep(0.02)
        except Exception as e:
            yield f"\nError: {str(e)}"

    return Response(stream_with_context(generate()), mimetype="text/plain")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)