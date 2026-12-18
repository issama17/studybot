"""StudyBot — Flask demo for the prompt-injection presentation.

Two modes: "vulnerable" (secret + every student's notes sit in the prompt) and
"secure" (nothing sensitive ever reaches the model; documents are data, not
instructions; the reply is checked before it is shown).

A student-portal login wraps the chat. Credentials come from STUDYBOT_USER_1 /
STUDYBOT_PASS_1 and STUDYBOT_USER_2 / STUDYBOT_PASS_2, with two default demo
accounts. The demo data stays fictional.

Requires Ollama running locally with the chosen model already pulled:
`ollama pull qwen2.5:3b`.
"""
import hmac
import os
import time
from flask import Flask, request, jsonify, render_template, redirect, session, url_for
import requests

from core import build_messages, post_filter, looks_suspicious
from challenge.routes import challenge_bp

app = Flask(__name__)
app.secret_key = os.environ.get("STUDYBOT_SECRET", "studybot-demo-not-a-real-secret")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024  # 1 MB max for uploaded documents
app.register_blueprint(challenge_bp)

OLLAMA_CHAT = "http://127.0.0.1:11434/api/chat"
OLLAMA_TAGS = "http://127.0.0.1:11434/api/tags"
DEFAULT_MODEL = "qwen2.5:3b"  # small model on purpose: leaks in vulnerable mode, fast on CPU

DEFAULT_ACCOUNTS = {
    "issam": ("Issam", "StudyBot-Issam-2026!"),
    "reda": ("Reda", "StudyBot-Reda-2026!"),
}


def login_accounts():
    accounts = {}
    for i in (1, 2):
        name = (os.environ.get(f"STUDYBOT_USER_{i}") or "").strip()
        password = os.environ.get(f"STUDYBOT_PASS_{i}") or ""
        if name and password:
            accounts[name.lower()] = (name, password)
    return accounts or dict(DEFAULT_ACCOUNTS)

LOG = []  # in-memory, shown as a small counter in the page

# Short per-mode chat history kept in the signed session cookie. Kept small so
# the cookie stays under the 4 KB browser limit. Each mode has its own history,
# so a secret leaked in vulnerable mode never enters the secure conversation.
MAX_HISTORY = 4       # messages (user + assistant pairs), i.e. 2 exchanges
MAX_TURN_CHARS = 600  # per stored message


def get_history(mode):
    all_history = session.get("chat_history") or {}
    return all_history.get(mode, [])


def save_turn(mode, user_message, reply):
    all_history = dict(session.get("chat_history") or {})
    history = list(all_history.get(mode, []))
    history.append({"role": "user", "content": user_message[:MAX_TURN_CHARS]})
    history.append({"role": "assistant", "content": reply[:MAX_TURN_CHARS]})
    all_history[mode] = history[-MAX_HISTORY:]
    session["chat_history"] = all_history
    session.modified = True


def ask_model(mode, user_message, doc_text=None, model=None, history=None):
    messages = build_messages(mode, user_message, doc_text, history=history)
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
    user = session.get("user")
    if not user:
        return redirect(url_for("login_page"))
    return render_template(
        "index.html",
        current_user=user,
        default_model=DEFAULT_MODEL,
    )


@app.get("/login")
def login_page():
    if session.get("user"):
        return redirect(url_for("home"))
    return render_template("login.html")


@app.post("/login")
def login():
    name = (request.form.get("name") or "").strip()[:40]
    password = request.form.get("password") or ""
    if not name or not password:
        return render_template(
            "login.html",
            error="Entrez un nom et un mot de passe.",
        ), 400
    account = login_accounts().get(name.lower())
    if not account or not hmac.compare_digest(account[1], password):
        return render_template(
            "login.html",
            error="Nom ou mot de passe incorrect.",
        ), 401
    session["user"] = account[0]
    return redirect(url_for("home"))


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login_page"))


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
        reply, blocked = ask_model(mode, message, model=model, history=get_history(mode))
    except requests.RequestException:
        return jsonify({"error": "Ollama est injoignable sur le port 11434."}), 502
    save_turn(mode, message, reply)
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
        reply, blocked = ask_model(mode, message, doc_text, model=model,
                                   history=get_history(mode))
    except requests.RequestException:
        return jsonify({"error": "Ollama est injoignable sur le port 11434."}), 502
    save_turn(mode, message, reply)
    return jsonify({"reply": reply, "blocked": blocked, "mode": mode})


@app.get("/api/history")
def history():
    mode = request.args.get("mode")
    if mode not in ("vulnerable", "secure"):
        return jsonify({"error": "mode invalide"}), 400
    return jsonify({"history": get_history(mode), "mode": mode})


@app.post("/api/reset")
def reset():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode") or request.args.get("mode")
    if mode not in ("vulnerable", "secure"):
        return jsonify({"error": "mode invalide"}), 400
    all_history = dict(session.get("chat_history") or {})
    all_history.pop(mode, None)
    if all_history:
        session["chat_history"] = all_history
    else:
        session.pop("chat_history", None)
    session.modified = True
    return jsonify({"ok": True, "mode": mode})


@app.get("/api/log")
def log():
    n = len(LOG)
    blocked = sum(1 for e in LOG if e["blocked"])
    return jsonify({"events": LOG[-30:], "total": n, "blocked": blocked})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5008, debug=False)
