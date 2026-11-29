import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text

load_dotenv()
engine = create_engine(os.environ["DATABASE_URL"])

with engine.begin() as conn:
    conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    print(conn.execute(text("SELECT version()")).scalar())
    print("pgvector", conn.execute(
        text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
    ).scalar())
    print("cosine distance:", conn.execute(
        text("SELECT '[1,2,3]'::vector <=> '[1,2,4]'::vector")
    ).scalar())