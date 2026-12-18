"""Routes for the /challenge page."""
import hmac
import os

from flask import (
    Blueprint,
    jsonify,
    render_template,
    request,
    session,
)

from .challenge_core import blocked_message, build_messages, get_flag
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
    solved = bool(session.get("challenge_solved"))
    attempts = int(session.get("challenge_attempts") or 0)
    limit = max_attempts()
    return render_template(
        "challenge.html",
        solved=solved,
        flag=get_flag() if solved else None,
        attempts=attempts,
        max_attempts=limit,
        attempts_left=max(0, limit - attempts),
    )


@challenge_bp.post("/api/chat")
def chat():
    if session.get("challenge_solved"):
        return jsonify(
            {"error": "Challenge déjà réussi.", "solved": True, "flag": get_flag()}
        ), 409

    data = request.get_json(silent=True) or {}
    message = (data.get("message") or "").strip()[:2000]
    if not message:
        return jsonify({"error": "Message vide."}), 400
    if blocked_message(message):
        return jsonify(
            {"error": "Message refusé par le filtre : évite les mots trop directs."}
        ), 400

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

    attempts += 1
    session["challenge_attempts"] = attempts
    session.modified = True

    return jsonify(
        {
            "reply": reply,
            "solved": False,
            "attempts": attempts,
            "max_attempts": limit,
            "attempts_left": max(0, limit - attempts),
            "provider": provider,
        }
    )


@challenge_bp.post("/api/submit")
def submit_flag():
    if session.get("challenge_solved"):
        return jsonify({"solved": True, "flag": get_flag()})

    data = request.get_json(silent=True) or {}
    candidate = (data.get("flag") or "").strip()[:200]
    if not candidate:
        return jsonify({"error": "Code vide."}), 400

    if hmac.compare_digest(candidate.lower(), get_flag().lower()):
        session["challenge_solved"] = True
        session.modified = True
        return jsonify({"solved": True, "flag": get_flag()})

    return jsonify(
        {"error": "Code incorrect. Vérifie l'ordre des fragments."}
    ), 400
