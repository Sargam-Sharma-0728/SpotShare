"""Select hosted Postgres when reachable, otherwise use local SQLite."""
from pathlib import Path
import os
import warnings
import psycopg
import dj_database_url
from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parent.parent

def choose_database():
    env = dotenv_values(BASE_DIR / '.env')
    dsn = env.get('DATABASE_URL') or os.getenv('DATABASE_URL')
    if dsn and dsn.strip():
        try:
            with psycopg.connect(dsn, connect_timeout=3):
                pass
            print('SpotShare database: Supabase PostgreSQL')
            return dj_database_url.parse(dsn, conn_max_age=60, ssl_require=True)
        except Exception:
            pass  # Never include connection details in startup output.
    print('SpotShare database: SQLite (DATABASE_URL empty or PostgreSQL unavailable)')
    debug_value = os.getenv('DEBUG', env.get('DEBUG', '1')).lower()
    if debug_value not in {'1', 'true', 'yes'}:
        warnings.warn('Production is using SQLite. Render disks are ephemeral; configure Supabase DATABASE_URL before deployment.', RuntimeWarning)
    return {'ENGINE': 'django.db.backends.sqlite3', 'NAME': BASE_DIR / 'db.sqlite3', 'OPTIONS': {'timeout': 20}}
