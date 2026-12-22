from fastapi import FastAPI, HTTPException, status, Depends
from . import schemas
from . import database, models
from sqlalchemy.orm import Session
from typing import List
from . import auth
from .routes import tasks, groups, ai
from starlette.middleware.sessions import SessionMiddleware
from dotenv import load_dotenv
from fastapi.middleware.cors import CORSMiddleware
import os
from contextlib import asynccontextmanager
from app.services.checkpoint import (
    open_checkpoint_pool,
    close_checkpoint_pool,
)
SESSION_SECRET_KEY = os.getenv("SESSION_SECRET_KEY")
if not SESSION_SECRET_KEY:
    raise RuntimeError("SESSION_SECRET_KEY is not in your environment file")
load_dotenv()
@asynccontextmanager
async def lifespan(app: FastAPI):
    
    open_checkpoint_pool()

    try:
        yield
    finally:
        
        close_checkpoint_pool()
app = FastAPI(lifespan=lifespan)

frontend_url = os.getenv("FRONTEND_URL", "http://localhost:3000","https://wonderful-truffle-71038a.netlify.app/")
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
    secret_key=SESSION_SECRET_KEY
)

app.include_router(auth.router)
app.include_router(tasks.router)
app.include_router(groups.router)
app.include_router(ai.router)

@app.get("/")
def root():
    return {"message": "Welcome to taskapi"}

@app.get("/health")
def health_check():
    return {"status": "healthy"}

