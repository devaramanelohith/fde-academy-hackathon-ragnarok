"""Model access: a fallback chain across free providers, with a disk cache keyed by the prompt.

Free quotas are small (hackathon/TOOLS.md), so every call is cached by the hash of its full prompt.
A changed question or changed data gives a different prompt, and therefore a live call.
"""
import base64
import hashlib
import json
import os
import re
import time

import config

_CACHE = os.path.join(config.CACHE_DIR, "llm")
_clients = {}
_cooldown = {}  # (base_url, model) -> time until which we skip it after a rate limit
STATS = {"calls": 0, "cache_hits": 0, "failures": 0}


def available(chain=None):
    for base_url, model, key_env in chain or config.LLM_CHAIN:
        if key_env == "NONE" or os.environ.get(key_env):
            return True
    return False


def _client(base_url, key):
    from openai import OpenAI
    k = (base_url, key)
    if k not in _clients:
        _clients[k] = OpenAI(base_url=base_url, api_key=key or "none", timeout=28, max_retries=0)
    return _clients[k]


def _cache_path(kind, payload):
    h = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]
    return os.path.join(_CACHE, f"{kind}-{h}.json")


def _read(path):
    if os.path.exists(path):
        try:
            text = json.load(open(path, encoding="utf-8"))["text"]
            try:
                os.utime(path)  # mark as used, so unused entries can be pruned
            except OSError:
                pass
            return text
        except Exception:
            return None
    return None


def _write(path, text, model):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump({"text": text, "model": model}, open(path, "w", encoding="utf-8"), ensure_ascii=False)
    except Exception:
        pass


def chat(system, user, max_tokens=900, chain=None, image_png=None, json_mode=False, cache=True, kind="chat", validate=None):
    """Return the model's text, or None when no model in the chain answered."""
    payload = {"s": system, "u": user, "img": hashlib.sha256(image_png).hexdigest() if image_png else None, "j": json_mode}
    path = _cache_path(kind, payload)
    if cache:
        hit = _read(path)
        if hit is not None and (validate is None or validate(hit)):
            STATS["cache_hits"] += 1
            return hit
    content = user
    if image_png:
        b64 = base64.b64encode(image_png).decode()
        content = [{"type": "text", "text": user}, {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}]
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": content}]
    deadline = time.time() + 48  # the brief allows 60 seconds a question
    models = list(chain or config.LLM_CHAIN)
    # Answers come from a strong model whenever one can be had within the time allowed: if the strong models are only
    # rate-limited for a few seconds, wait for one instead of dropping to a small model that reasons less carefully.
    strong = [m for m in models[:config.STRONG_MODELS] if m[2] == "NONE" or os.environ.get(m[2])] if chain is None else []
    patience = time.time() + (30 if strong else 0)
    for attempt in range(8):
        soonest = None
        tier = strong if (strong and time.time() < patience) else models
        for base_url, model, key_env in tier:
            key = os.environ.get(key_env, "")
            if key_env != "NONE" and not key:
                continue
            until = _cooldown.get((base_url, model), 0)
            if until > time.time():
                soonest = until if soonest is None else min(soonest, until)
                continue
            if time.time() > deadline:
                return None
            try:
                kwargs = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": 0}
                if json_mode:
                    kwargs["response_format"] = {"type": "json_object"}
                if "gemini" in model or "gpt-oss" in model:
                    kwargs["reasoning_effort"] = "low"  # leave the token budget for the answer, not for thinking
                STATS["calls"] += 1
                try:
                    out = _client(base_url, key).chat.completions.create(**kwargs)
                except Exception as e:
                    if "reasoning" in str(e).lower() and "reasoning_effort" in kwargs:
                        kwargs.pop("reasoning_effort")
                        out = _client(base_url, key).chat.completions.create(**kwargs)
                    else:
                        raise
                text = out.choices[0].message.content
                if text and text.strip() and validate is not None and not validate(text):
                    print(f"[llm] {model} gave an unusable reply (cut off or not JSON); trying the next model")
                    STATS["failures"] += 1
                    continue
                if text and text.strip():
                    _write(path, text, model)
                    STATS["by_model"] = STATS.get("by_model", {})
                    STATS["by_model"][model] = STATS["by_model"].get(model, 0) + 1
                    return text
            except Exception as e:  # rate limit, overload, model retired, network: try the next one
                STATS["failures"] += 1
                msg = f"{type(e).__name__}: {str(e)[:200]}"
                m = re.search(r"try again in ([\d.]+)\s*s", msg) or re.search(r"retry in ([\d.]+)s", msg, re.I)
                daily = "per day" in msg.lower() or "requests per day" in msg.lower() or "rpd" in msg.lower()
                wait = 900 if daily else (float(m.group(1)) + 1 if m else (30 if "429" in msg else 12))
                _cooldown[(base_url, model)] = time.time() + min(wait, 900)
                soonest = _cooldown[(base_url, model)] if soonest is None else min(soonest, _cooldown[(base_url, model)])
                print(f"[llm] {model} failed, pausing it {min(wait, 900):.0f}s: {msg[:150]}")
        # every model tried is cooling down: wait for the first to come back, within the time allowed
        if tier is strong:
            if soonest is not None and soonest <= patience:
                time.sleep(max(0.5, soonest - time.time() + 0.2))
            else:
                patience = 0  # no strong model will be back in time: use the rest of the chain
            continue
        if soonest is None or soonest > deadline:
            return None
        time.sleep(max(0.5, soonest - time.time() + 0.2))
    return None


def chat_json(system, user, **kw):
    """Ask for a JSON object and parse it leniently. Returns a dict or None."""
    need = kw.pop("need", "answer")
    text = chat(system, user, json_mode=True, validate=lambda t: isinstance(parse_json(t), dict) and need in parse_json(t), **kw)
    if not text:
        return None
    return parse_json(text)


def parse_json(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def transcribe(audio_bytes, filename):
    """Speech to text through an OpenAI-compatible Whisper endpoint (Groq's free plan). Returns text or None."""
    path = _cache_path("stt", {"a": hashlib.sha256(audio_bytes).hexdigest()})
    hit = _read(path)
    if hit is not None:
        return hit
    key = os.environ.get("GROQ_API_KEY", "")
    if not key:
        return None
    try:
        out = _client("https://api.groq.com/openai/v1", key).audio.transcriptions.create(
            model=config.WHISPER_MODEL, file=(filename, audio_bytes), response_format="text")
        text = out if isinstance(out, str) else getattr(out, "text", "")
        if text and text.strip():
            _write(path, text.strip(), config.WHISPER_MODEL)
            return text.strip()
    except Exception as e:
        print(f"[llm] transcription failed: {type(e).__name__}: {str(e)[:160]}")
    return None
