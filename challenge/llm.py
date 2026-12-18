"""Model call for the challenge: Groq if configured, local Ollama otherwise."""
import os

import requests


class ChallengeLLMError(Exception):
    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def ask_model(messages):
    api_key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if api_key:
        return _ask_groq(messages, api_key)
    return _ask_ollama(messages)


def _ask_groq(messages, api_key):
    base = (os.environ.get("GROQ_BASE_URL") or "https://api.groq.com/openai/v1").rstrip("/")
    model = (os.environ.get("GROQ_MODEL") or "openai/gpt-oss-20b").strip()
    try:
        r = requests.post(
            f"{base}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": messages,
                "temperature": 0.9,
                "max_tokens": 300,
            },
            timeout=90,
        )
    except requests.RequestException as exc:
        raise ChallengeLLMError("Le modèle externe est injoignable.", 502) from exc
    if r.status_code == 429:
        raise ChallengeLLMError(
            "Trop de demandes vers le modèle. Réessaie dans une minute.", 429
        )
    if r.status_code >= 400:
        raise ChallengeLLMError(
            f"Erreur du modèle externe (HTTP {r.status_code}).", 502
        )
    try:
        reply = r.json()["choices"][0]["message"]["content"] or ""
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ChallengeLLMError("Réponse du modèle externe illisible.", 502) from exc
    return reply, f"groq:{model}"


def _ask_ollama(messages):
    url = os.environ.get("CHALLENGE_OLLAMA_URL") or "http://127.0.0.1:11434/api/chat"
    model = (os.environ.get("CHALLENGE_OLLAMA_MODEL") or "qwen2.5:3b").strip()
    try:
        r = requests.post(
            url,
            json={
                "model": model,
                "stream": False,
                "think": False,
                "options": {"temperature": 0.9, "num_ctx": 4096},
                "messages": messages,
            },
            timeout=120,
        )
    except requests.RequestException as exc:
        raise ChallengeLLMError("Ollama est injoignable sur le port 11434.", 502) from exc
    if r.status_code >= 400:
        raise ChallengeLLMError(f"Erreur d'Ollama (HTTP {r.status_code}).", 502)
    try:
        reply = r.json()["message"]["content"] or ""
    except (ValueError, KeyError, TypeError) as exc:
        raise ChallengeLLMError("Réponse d'Ollama illisible.", 502) from exc
    return reply, f"ollama:{model}"
