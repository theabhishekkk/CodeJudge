from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError

from codejudge.api.middleware import BatchRequestSizeLimitMiddleware
from codejudge.api.routers import ai, auth, batches, health, problems, stats, submissions
from codejudge.core.config import get_settings

settings = get_settings()
if insecure_settings := settings.insecure_production_settings():
    raise RuntimeError("Refusing to start in production: " + "; ".join(insecure_settings))

app = FastAPI(title="CodeJudge", version="0.1.0")
app.add_middleware(
    BatchRequestSizeLimitMiddleware,
    path=f"{settings.API_PREFIX}/batches",
    max_bytes=settings.BATCH_REQUEST_MAX_BYTES,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ALLOW_ORIGINS.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(ai.router, prefix="/api")
app.include_router(problems.router, prefix="/api")
app.include_router(batches.router, prefix="/api")
app.include_router(submissions.router, prefix="/api")
app.include_router(submissions.router)
app.include_router(stats.router, prefix="/api")


def _sanitize_validation_error(value: object) -> object:
    if isinstance(value, str):
        return value.encode("utf-8", errors="replace").decode("utf-8")
    if isinstance(value, list):
        return [_sanitize_validation_error(item) for item in value]
    if isinstance(value, dict):
        return {
            key: _sanitize_validation_error(item)
            for key, item in value.items()
            if key != "input"
        }
    return value


@app.exception_handler(RequestValidationError)
async def handle_request_validation_error(
    _request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    errors = _sanitize_validation_error(jsonable_encoder(exc.errors()))
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(DataError)
async def handle_invalid_database_value(_request: Request, _exc: DataError) -> JSONResponse:
    """Values the database cannot represent (malformed UUID, oversized integer) are client errors."""
    return JSONResponse(status_code=422, content={"detail": "Invalid identifier or value"})


@app.get("/")
async def root() -> dict[str, str]:
    return {"message": "CodeJudge API"}
