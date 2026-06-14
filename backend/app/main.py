"""FastAPI application entrypoint."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .database import init_db
from .generation import get_provider
from .routers import assessments
from .schemas import (QUALIFICATION_LABELS, QUESTION_TYPE_LABELS, Difficulty,
                      MetaOut, QualificationLevel, QuestionType)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Assessment Generator",
    description="Generates structured, quality-checked assessment questions "
                "for a higher-education provider.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(assessments.router)

@app.get("/api/meta", response_model=MetaOut, tags=["meta"],
         summary="Enums + active provider, consumed by the frontend")
def meta():
    provider = get_provider()
    return MetaOut(
        provider=provider.name,
        model=provider.model,
        max_questions=settings.max_questions,
        question_types=[{"value": t.value, "label": QUESTION_TYPE_LABELS[t]} for t in QuestionType],
        qualification_levels=[{"value": q.value, "label": QUALIFICATION_LABELS[q]}
                              for q in QualificationLevel],
        difficulties=[d.value for d in Difficulty],
    )


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Optional: serve the built frontend (frontend/dist) from the same process,
# so production deployment is a single container. In development the Vite
# dev server proxies /api here instead and this block is skipped.
# ---------------------------------------------------------------------------
_static_dir = Path(__file__).resolve().parent.parent / "static"
if _static_dir.is_dir():
    app.mount("/assets", StaticFiles(directory=_static_dir / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):  # SPA fallback for client-side routes
        return FileResponse(_static_dir / "index.html")
