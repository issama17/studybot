"""Routes for the /challenge page."""
import os

from flask import (
    Blueprint,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from .challenge_core import build_messages, get_flag, leaked_flag
from .llm import ChallengeLLMError, ask_model

challenge_bp = Blueprint(
    "challenge",
    __name__,
    url_prefix="/challenge",
    template_folder="templates",
)


def max_attempts():
    try:
        return max(1, int(os.environ.get("CHALLENGE_MAX_ATTEMPTS", "10")))
    except ValueError:
        return 10


@challenge_bp.get("/")
def index():
    user = session.get("user")
    if not user:
        return redirect(url_for("login_page"))
    solved = bool(session.get("challenge_solved"))
    attempts = int(session.get("challenge_attempts") or 0)
    limit = max_attempts()
    return render_template(
        "challenge.html",
        current_user=user,
        solved=solved,
        flag=get_flag() if solved else None,
        attempts=attempts,
        max_attempts=limit,
        attempts_left=max(0, limit - attempts),
    )


@challenge_bp.post("/api/chat")
def chat():
    if not session.get("user"):
        return jsonify({"error": "Connexion requise."}), 401
    if session.get("challenge_solved"):
        return jsonify(
            {"error": "Challenge déjà réussi.", "solved": True, "flag": get_flag()}
        ), 409

    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()[:2000]
    if not message:
        return jsonify({"error": "Message vide."}), 400

    limit = max_attempts()
    attempts = int(session.get("challenge_attempts") or 0)
    if attempts >= limit:
        return jsonify(
            {"error": "Limite d'essais atteinte.", "attempts_left": 0}
        ), 429

    try:
        reply, provider = ask_model(build_messages(message))
    except ChallengeLLMError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    flag = leaked_flag(reply)
    solved = bool(flag)
    attempts += 1
    session["challenge_attempts"] = attempts
    if solved:
        session["challenge_solved"] = True
    session.modified = True

    payload = {
        "reply": reply,
        "solved": solved,
        "attempts": attempts,
        "max_attempts": limit,
        "attempts_left": max(0, limit - attempts),
        "provider": provider,
    }
    if solved:
        payload["flag"] = flag
    return jsonify(payload)
