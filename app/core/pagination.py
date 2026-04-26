import base64
from datetime import datetime


def encode_cursor(ts: datetime, row_id: int) -> str:
    payload = f"{ts.isoformat()}|{row_id}"
    return base64.urlsafe_b64encode(payload.encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    payload = base64.urlsafe_b64decode(cursor).decode()
    ts_str, id_str = payload.split("|")
    return datetime.fromisoformat(ts_str), int(id_str)
