"""Serve the assistant on Modal (free monthly credits; no monthly fee).

  1. Sign in once:   modal setup
  2. Deploy:         modal deploy deploy/modal_app.py

The image is built the same way as the kit's Dockerfile: the same packages, the embedding model fetched at
build time, the data room ingested once so a broken loader fails the build. The model keys are read from
app/.env on your laptop at deploy time and stored as a Modal secret; they are never written into the image.
"""
import os

import modal

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NAME = "fde-academy-hackathon-ragnarok"


def _keys():
    """The *_API_KEY lines of app/.env (only present on the laptop that deploys)."""
    out = {}
    path = os.path.join(ROOT, "app", ".env")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8-sig"):
            k, eq, v = line.strip().partition("=")
            if eq and not k.startswith("#") and v.strip() and k.strip().endswith("_API_KEY"):
                out[k.strip()] = v.strip()
    return out


image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("libgl1", "libglib2.0-0")  # what the local OCR model's image library needs
    .pip_install_from_requirements(os.path.join(ROOT, "app", "requirements.txt"))
    .env({"PYTHONUNBUFFERED": "1", "FASTEMBED_CACHE_PATH": "/srv/.models", "HF_HOME": "/srv/.models/hf", "HF_HUB_DISABLE_TELEMETRY": "1"})
    .run_commands("python -c \"from fastembed import TextEmbedding; TextEmbedding(model_name='BAAI/bge-small-en-v1.5')\"")
    .add_local_dir(os.path.join(ROOT, "app"), "/srv/app", copy=True, ignore=[".env", "**/__pycache__", "**/*.pyc"])
    .add_local_dir(os.path.join(ROOT, "data"), "/srv/data", copy=True)
    # Ingest once at build time: fails the build if a loader breaks. Scans and audio come from the committed cache.
    .run_commands("cd /srv && python -c \"import sys; sys.path.insert(0, 'app'); from engine import Engine; print(len(Engine().chunks), 'chunks')\"")
)

app = modal.App(NAME)


@app.function(
    image=image,
    secrets=[modal.Secret.from_dict(_keys())],
    cpu=2,
    memory=2048,
    min_containers=1,   # always warm: the judges' first question must not wait for a cold start
    max_containers=1,   # one container, so a follow-up question finds its conversation
    timeout=120,
)
@modal.concurrent(max_inputs=20)
@modal.asgi_app()
def web():
    import sys

    sys.path.insert(0, "/srv/app")
    import app as lanesure  # /srv/app/app.py: builds the Engine and exposes the FastAPI app

    return lanesure.app
