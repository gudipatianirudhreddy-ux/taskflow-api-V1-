from contextlib import asynccontextmanager

from fastapi import FastAPI
from . import auth
from .routes import tasks, groups, ai
from starlette.middleware.sessions import SessionMiddleware
from dotenv import load_dotenv
from fastapi.middleware.cors import CORSMiddleware
import os

load_dotenv()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Open one bounded checkpoint pool per Cloud Run instance and initialize
    # LangGraph's checkpoint tables before accepting traffic.
    from .services.checkpoint import checkpointer, pool

    pool.open(wait=True)
    try:
        checkpointer.setup()
        yield
    finally:
        pool.close()


session_secret = os.getenv("SESSION_SECRET_KEY")
if not session_secret:
    raise RuntimeError("SESSION_SECRET_KEY must be configured.")

app = FastAPI(lifespan=lifespan)

frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000")
allowed_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", f"{frontend_url},http://localhost:3000").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(
    SessionMiddleware,
    secret_key=session_secret
)

app.include_router(auth.router)
app.include_router(tasks.router)
app.include_router(groups.router)
app.include_router(ai.router)

@app.get("/health", tags=["health"])
def health_check():
    """Lightweight liveness endpoint for Cloud Run."""
    return {"status": "ok"}


@app.get("/")
def root():
    return {"message": "Welcome to taskapi"}
