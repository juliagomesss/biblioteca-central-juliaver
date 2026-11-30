import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "biblioteca-central-local-dev-key-change-in-production")
    # SQLite é adequado para execução local em uma única máquina.
    # Para compartilhar os mesmos dados entre máquinas, configure DATABASE_URL
    # com o endereço de um PostgreSQL hospedado (Render, Neon, Supabase etc.).
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
    elif database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)

    SQLALCHEMY_DATABASE_URI = database_url or f"sqlite:///{(BASE_DIR / 'instance' / 'biblioteca.db').as_posix()}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    WTF_CSRF_TIME_LIMIT = None
    MAX_CONTENT_LENGTH = 6 * 1024 * 1024
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
    AUTO_CREATE_DB = True
