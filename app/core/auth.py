import secrets
from fastapi import Header, HTTPException
from app.core.config import settings


async def require_operator(x_api_key: str = Header(...)) -> None:
    if not secrets.compare_digest(x_api_key, settings.operator_api_key):
        raise HTTPException(status_code=401, detail="Invalid API key")


async def require_any_key(x_api_key: str = Header(...)) -> None:
    if not (
        secrets.compare_digest(x_api_key, settings.operator_api_key)
        or secrets.compare_digest(x_api_key, settings.readonly_api_key)
    ):
        raise HTTPException(status_code=401, detail="Invalid API key")
