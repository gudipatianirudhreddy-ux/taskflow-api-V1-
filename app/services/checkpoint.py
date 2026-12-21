import os

from dotenv import load_dotenv
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from langgraph.checkpoint.postgres import PostgresSaver

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not in your environment file")


pool = ConnectionPool(
    conninfo=DATABASE_URL,
    kwargs={
        "autocommit": True,
        "row_factory": dict_row
    },
    min_size=1,
    max_size=5,
    timeout=30,
    max_waiting=10,
    open=False,
)

checkpointer = PostgresSaver(pool)

def open_checkpoint_pool():
    pool.open(wait=True)


def close_checkpoint_pool():
    pool.close()



