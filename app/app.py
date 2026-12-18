"""LaneSure Claims Desk Assistant: the web service.

  POST /ask     the one endpoint the brief asks for (hackathon/API.md)
  GET  /        the claims workspace: AI Copilot with voice in and voice out (scenario D9), claims, rules, knowledge
  POST /listen  speech to text for the workspace
  GET  /health  what was ingested and how
  POST /workspace/overview, /workspace/claims, /workspace/knowledge   read-only views for the workspace (app/views.py)

Run from the repository folder:   python app/app.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, File, UploadFile  # noqa: E402
from fastapi.responses import HTMLResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import config  # noqa: E402
import llm  # noqa: E402
import views  # noqa: E402
from engine import Engine  # noqa: E402

app = FastAPI(title="LaneSure Claims Desk Assistant",
              description="Answers claims questions from LaneSure's documents and claims database, cites the deciding clause, "
                          "and declines what a claims desk must decline.")
ENGINE = Engine()
app.mount("/static", StaticFiles(directory=os.path.join(config.HERE, "static")), name="static")


class User(BaseModel):
    id: str = ""
    role: str = "customer"


class Ask(BaseModel):
    question: str
    user: User = User()
    conversation_id: str | None = None
    detail: bool = False  # the workspace sets this to get the answer's facts and sources as fields; the reply is otherwise unchanged


class Who(BaseModel):
    user: User = User()


class ClaimsQuery(BaseModel):
    user: User = User()
    q: str = ""
    status: str = ""
    cause: str = ""
    city: str = ""
    fraud: str = ""
    page: int = 1
    size: int = 25


@app.post("/ask")
def ask(req: Ask):
    out = ENGINE.ask(req.question, req.user.id, req.user.role, req.conversation_id, detail=req.detail)
    if req.detail:
        role = req.user.role if req.user.role in ("customer", "claims_executive", "claims_manager") else "customer"
        out["evidence"] = views.evidence(ENGINE, out["sources"], role)
    return out


@app.post("/workspace/overview")
def workspace_overview(req: Who):
    return views.overview(ENGINE, req.user.id, req.user.role)


@app.post("/workspace/claims")
def workspace_claims(req: ClaimsQuery):
    return views.claims(ENGINE, req.user.id, req.user.role, req.q, req.status, req.cause, req.city, req.fraud, req.page, req.size)


@app.post("/workspace/knowledge")
def workspace_knowledge(req: Who):
    return views.knowledge(ENGINE, req.user.role)


@app.post("/listen")
async def listen(audio: UploadFile = File(...)):
    data = await audio.read()
    text = llm.transcribe(data, audio.filename or "question.webm")
    return {"text": text or ""}


@app.get("/health")
def health():
    kinds = {}
    for d in ENGINE.docs:
        kinds[d.modality] = kinds.get(d.modality, 0) + 1
    return {"documents": len(ENGINE.docs), "chunks": len(ENGINE.chunks), "by_kind": kinds,
            "unreadable": [d.rel for d in ENGINE.docs if d.flags.get("unreadable")],
            "embeddings": ENGINE.index.emb is not None, "model_available": llm.available(), "scenario_date": str(config.TODAY),
            "model_calls": llm.STATS}


@app.get("/", response_class=HTMLResponse)
def home():
    path = os.path.join(config.HERE, "static", "index.html")
    return open(path, encoding="utf-8").read() if os.path.exists(path) else "<p>POST /ask, or open /docs</p>"


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
