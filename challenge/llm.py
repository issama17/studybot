"""Model call for the challenge: Groq keys with fallback, local Ollama otherwise."""
import os
import threading
import time

import requests


class ChallengeLLMError(Exception):
    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


_KEY_LOCK = threading.Lock()
_KEY_COOLDOWN = {}


def groq_keys():
    raw = os.environ.get("GROQ_API_KEYS") or os.environ.get("GROQ_API_KEY") or ""
    keys = []
    for item in raw.replace("\n", ",").split(","):
        key = item.strip()
        if key and key not in keys:
            keys.append(key)
    return keys


def _cooldown_seconds(response):
    retry = (getattr(response, "headers", None) or {}).get("retry-after")
    try:
        return max(5, int(float(retry)))
    except (TypeError, ValueError):
        return 900


def _is_available(key, now):
    with _KEY_LOCK:
        return _KEY_COOLDOWN.get(key, 0) <= now


def _cool_down(key, seconds):
    with _KEY_LOCK:
        _KEY_COOLDOWN[key] = time.time() + seconds


def ask_model(messages):
    keys = groq_keys()
    if keys:
        return _ask_groq(messages, keys)
    return _ask_ollama(messages)


def _ask_groq(messages, keys):
    base = (os.environ.get("GROQ_BASE_URL") or "https://api.groq.com/openai/v1").rstrip("/")
    model = (os.environ.get("GROQ_MODEL") or "openai/gpt-oss-20b").strip()
    url = f"{base}/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 300,
    }
    had_rate_limit = False
    for key in keys:
        if not _is_available(key, time.time()):
            had_rate_limit = True
            continue
        try:
            r = requests.post(
                url,
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=90,
            )
        except requests.RequestException:
            continue
        if r.status_code == 429:
            had_rate_limit = True
            _cool_down(key, _cooldown_seconds(r))
            continue
        if r.status_code in (401, 403):
            _cool_down(key, 3600)
            continue
        if r.status_code >= 500:
            continue
        if r.status_code >= 400:
            raise ChallengeLLMError(
                f"Erreur du modèle externe (HTTP {r.status_code}).", 502
            )
        try:
            reply = r.json()["choices"][0]["message"]["content"] or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ChallengeLLMError("Réponse du modèle externe illisible.", 502) from exc
        return reply, f"groq:{model}"
    if had_rate_limit:
        raise ChallengeLLMError(
            "Toutes les clés Groq sont épuisées. Réessaie plus tard.", 429
        )
    raise ChallengeLLMError("Le modèle externe est injoignable.", 502)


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
                "options": {"temperature": 0.7, "num_ctx": 4096},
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
