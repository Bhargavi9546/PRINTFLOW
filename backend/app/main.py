"""PrintFlow AI — FastAPI entry point.  Run:  uvicorn app.main:app --reload"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from .config import settings
from .database import Base, engine, SessionLocal
from .models import Business
from .routers import customer, owner, marketplace, ops

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("printflow")

def startup():
    from .migrate import migrate
    migrate()  # additive: new tables/columns only, existing data kept
    with SessionLocal() as db:
        if not db.query(Business).first():
            from .seed import seed
            log.info("Empty database: loading sample data")
            seed(reset=False)
    if settings.SECRET_KEY == "dev-only-change-me":
        log.warning("Using the default SECRET_KEY. Set SECRET_KEY in backend/.env for anything beyond a local demo.")
    log.info("PrintFlow AI running in %s", "AI Mode" if settings.ai_enabled else "Demo Mode (no LLM key)")


@asynccontextmanager
async def lifespan(_app):
    startup()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="PrintFlow AI API",
    description="Smarter Orders. Faster Printing. Better Business. — Agentic print-order processing backend.",
    version="1.0.0",
)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(SQLAlchemyError)
async def db_error(request: Request, exc: SQLAlchemyError):
    log.exception("Database error")
    return JSONResponse(status_code=500, content={"detail": "A database error occurred. Please try again."})


@app.exception_handler(Exception)
async def any_error(request: Request, exc: Exception):
    log.exception("Unhandled error")
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on the server."})


@app.get("/api/health", tags=["System"])
def health():
    return {"status": "ok", "mode": "ai" if settings.ai_enabled else "demo"}


app.include_router(customer.router)
app.include_router(owner.router)
app.include_router(marketplace.router)
app.include_router(ops.router)
app.include_router(ops.public)
