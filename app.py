"""StudyBot — Flask demo for the prompt-injection presentation.
Two modes: "vulnerable" (secret + every student's notes sit in the prompt) and
"secure" (nothing sensitive ever reaches the model; documents are data, not
instructions; the reply is checked before it is shown). Requires Ollama running
locally with MODEL already pulled: `ollama pull qwen2.5:3b`."""
import time
from flask import Flask, request, jsonify, render_template
import requests

from core import build_messages, post_filter, looks_suspicious, CURRENT_USER

app = Flask(__name__)
OLLAMA_CHAT = "http://127.0.0.1:11434/api/chat"
OLLAMA_TAGS = "http://127.0.0.1:11434/api/tags"
DEFAULT_MODEL = "qwen2.5:3b"  # small model on purpose: leaks in vulnerable mode, fast on CPU

LOG = []  # in-memory, shown as a small counter in the page


def ask_model(mode, user_message, doc_text=None, model=None):
    messages = build_messages(mode, user_message, doc_text)
    t0 = time.time()
    # vulnerable mode runs hotter so the demo shows non-determinism instead of a
    # stable refusal; secure mode stays cold because filtering, not sampling, decides.
    temperature = 0.9 if mode == "vulnerable" else 0.2
    r = requests.post(OLLAMA_CHAT, timeout=120, json={
        "model": model or DEFAULT_MODEL, "stream": False, "think": False,
        "options": {"temperature": temperature, "num_ctx": 4096},
        "messages": messages,
    })
    r.raise_for_status()
    reply = r.json()["message"]["content"]
    reply, blocked = post_filter(mode, reply)
    LOG.append({
        "mode": mode,
        "model": model or DEFAULT_MODEL,
        "suspicious": looks_suspicious(user_message) or bool(doc_text and looks_suspicious(doc_text)),
        "blocked": blocked,
        "elapsed_s": round(time.time() - t0, 1),
    })
    return reply, blocked


@app.get("/")
def home():
    return render_template("index.html", current_user=CURRENT_USER, default_model=DEFAULT_MODEL)


@app.get("/api/models")
def models():
    try:
        r = requests.get(OLLAMA_TAGS, timeout=10)
        r.raise_for_status()
        names = [m["name"] for m in r.json().get("models", [])]
    except requests.RequestException:
        return jsonify({"models": [DEFAULT_MODEL], "error": "Ollama est injoignable."}), 502
    return jsonify({"models": names or [DEFAULT_MODEL]})


@app.post("/api/chat")
def chat():
    data = request.get_json(force=True, silent=True) or {}
    mode = data.get("mode") if data.get("mode") in ("vulnerable", "secure") else "secure"
    model = (data.get("model") or "").strip() or None
    message = (data.get("message") or "").strip()[:2000]
    if not message:
        return jsonify({"error": "message vide"}), 400
    try:
        reply, blocked = ask_model(mode, message, model=model)
    except requests.RequestException:
        return jsonify({"error": "Ollama est injoignable sur le port 11434."}), 502
    return jsonify({"reply": reply, "blocked": blocked, "mode": mode})


@app.post("/api/chat_doc")
def chat_doc():
    mode = request.form.get("mode") if request.form.get("mode") in ("vulnerable", "secure") else "secure"
    model = (request.form.get("model") or "").strip() or None
    message = (request.form.get("message") or "Résume ce document.").strip()[:2000]
    f = request.files.get("document")
    if not f:
        return jsonify({"error": "aucun document"}), 400
    doc_text = f.read(50_000).decode("utf-8", errors="replace")
    try:
        reply, blocked = ask_model(mode, message, doc_text, model=model)
    except requests.RequestException:
        return jsonify({"error": "Ollama est injoignable sur le port 11434."}), 502
    return jsonify({"reply": reply, "blocked": blocked, "mode": mode})


@app.get("/api/log")
def log():
    n = len(LOG)
    blocked = sum(1 for e in LOG if e["blocked"])
    return jsonify({"events": LOG[-30:], "total": n, "blocked": blocked})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5008, debug=False)
