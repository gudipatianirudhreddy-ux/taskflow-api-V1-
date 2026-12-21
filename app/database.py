from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from dotenv import load_dotenv
import os
load_dotenv()
from sqlalchemy.orm import Session

# DB_HOST = os.getenv("DATABASE_HOST")
# DB_PORT = os.getenv("DATABASE_PORT")
# DB_NAME = os.getenv("DATABASE_NAME")
# DB_USER = os.getenv("DATABASE_USER")
# DB_PASSWORD = os.getenv("DATABASE_PASSWORD")

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not in your environment file")

engine_options = {"pool_pre_ping": True}

# Bound connections per Cloud Run instance. SQLite test databases use their
# dialect defaults because StaticPool/SingletonThreadPool do not accept these
# QueuePool-specific settings.
if not DATABASE_URL.startswith("sqlite"):
    engine_options.update(
        pool_size=int(os.getenv("DB_POOL_SIZE", "3")),
        max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "2")),
        pool_timeout=int(os.getenv("DB_POOL_TIMEOUT_SECONDS", "30")),
        pool_recycle=int(os.getenv("DB_POOL_RECYCLE_SECONDS", "1800")),
    )

engine = create_engine(DATABASE_URL, **engine_options)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()



def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
    