# Packs the assistant and LaneSure's data into one container for Google Cloud Run or any container host.
FROM python:3.12-slim
# libgl1 and libglib2.0-0 are what the local OCR model's image library needs.
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 FASTEMBED_CACHE_PATH=/srv/.models HF_HUB_DISABLE_TELEMETRY=1
COPY app/requirements.txt app/requirements.txt
RUN pip install --no-cache-dir -r app/requirements.txt
# Fetch the small embedding model at build time, so the container never downloads anything when it starts.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding(model_name='BAAI/bge-small-en-v1.5')"
COPY . .
# Ingest the data room once at build time: this fills the embedding cache and fails the build if a loader breaks.
# Scans, images and audio are read from the committed cache (keyed by file hash), so no key is needed here.
RUN python -c "import sys; sys.path.insert(0, 'app'); from engine import Engine; e = Engine(); print(len(e.chunks), 'chunks')"
# Keys are set as environment variables on the host (GROQ_API_KEY, GEMINI_API_KEY), never in this file.
CMD ["python", "app/app.py"]
