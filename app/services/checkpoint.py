import os

from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from langgraph.checkpoint.postgres import PostgresSaver

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL must be configured for AI checkpointing.")

pool = ConnectionPool(
    conninfo=DATABASE_URL,
    min_size=int(os.getenv("CHECKPOINT_POOL_MIN_SIZE", "0")),
    max_size=int(os.getenv("CHECKPOINT_POOL_MAX_SIZE", "3")),
    timeout=float(os.getenv("CHECKPOINT_POOL_TIMEOUT_SECONDS", "30")),
    open=False,
    kwargs={
        "autocommit": True,
        "row_factory": dict_row
    }
)

checkpointer = PostgresSaver(pool)


