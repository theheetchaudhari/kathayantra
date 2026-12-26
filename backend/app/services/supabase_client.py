import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from supabase import Client, create_client

_BACKEND_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


def _get_required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(
            f"Missing required Supabase environment variable: {name}. "
            "Set it in backend/.env."
        )
    return value


@lru_cache(maxsize=1)
def get_supabase_client() -> Client:
    """Return a cached Supabase client configured from backend environment variables."""
    if _BACKEND_ENV_PATH.exists():
        load_dotenv(_BACKEND_ENV_PATH, override=False)

    supabase_url = _get_required_env("SUPABASE_URL")
    supabase_secret_key = _get_required_env("SUPABASE_SECRET_KEY")

    return create_client(supabase_url, supabase_secret_key)
