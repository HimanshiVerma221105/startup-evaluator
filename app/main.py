

import logging, os, threading, uuid
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from .logging_conf import setup_logging
setup_logging()

from . import db                                  # noqa: E402
from .flow import run_flow                        # noqa: E402
from .report import render_markdown               # noqa: E402
from .schemas import IdeaInput                    # noqa: E402

log = logging.getLogger("api")
_slots = threading.BoundedSemaphore(int(os.getenv("MAX_CONCURRENT_RUNS", "2")))

@asynccontextmanager
async def lifespan(app):
    db.init()
    log.info("startup", extra={"stale_failed": db.mark_stale_failed(),
                               "purged": db.purge_old(int(os.getenv("RETENTION_DAYS", "30")))})
    yield

app = FastAPI(title="Startup Idea Evaluator", lifespan=lifespan)
app.add_middleware(CORSMiddleware,
                   allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:7860").split(","),
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

class Decision(BaseModel):
    action: Literal["approve", "reject"]
    reviewer: str = Field(min_length=2, max_length=60)
    note: str = Field(default="", max_length=500)

def _execute(run_id: str, idea: IdeaInput):
    try:
        state = run_flow(idea, run_id)
        db.save_state(run_id, state)
    except Exception as e:                        # run_flow should never raise, but be safe
        log.error("execute_crashed", extra={"run": run_id, "error": str(e)[:300]})
        db.set_failed(run_id)
    finally:
        _slots.release()

@app.get("/health")
def health():
    return {"ok": True}

@app.post("/evaluations", status_code=202)
def create(idea: IdeaInput, bg: BackgroundTasks):     # invalid input -> automatic 422
    if not _slots.acquire(blocking=False):
        raise HTTPException(429, "Server is busy with other evaluations. Try again in a minute.")
    run_id = str(uuid.uuid4())
    try:
        db.create_run(run_id, idea)
        bg.add_task(_execute, run_id, idea)
    except Exception:
        _slots.release()
        raise
    log.info("run_created", extra={"run": run_id})
    return {"run_id": run_id}

@app.get("/evaluations/{run_id}")
def get(run_id: str):
    d = db.load(run_id)
    if not d:
        raise HTTPException(404, "Run not found")
    return d

@app.post("/evaluations/{run_id}/decision")
def decision(run_id: str, body: Decision):
    new = db.decide(run_id, body.action, body.reviewer, body.note)
    if new is None:
        raise HTTPException(409, "This run is not awaiting approval (already decided, still running, or failed).")
    log.info("human_decision", extra={"run": run_id, "action": body.action, "who": body.reviewer})
    return {"status": new}

@app.get("/evaluations/{run_id}/export", response_class=PlainTextResponse)
def export(run_id: str):
    d = db.load(run_id)
    if not d:
        raise HTTPException(404, "Run not found")
    if d["status"] != "approved":
        raise HTTPException(409, "Export is only available after human approval.")
    return render_markdown(d)