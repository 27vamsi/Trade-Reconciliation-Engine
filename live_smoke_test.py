import argparse
import asyncio
import os
import sys
from datetime import datetime

import httpx


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


async def _get_json(client: httpx.AsyncClient, path: str, headers: dict[str, str] | None = None) -> tuple[int, object]:
    response = await client.get(path, headers=headers)
    try:
        payload = response.json()
    except ValueError:
        payload = {"raw": response.text}
    return response.status_code, payload


async def run(base_url: str, api_key: str | None, duration_s: int, require_ready: bool) -> int:
    headers = {"x-api-key": api_key} if api_key else None
    ok = True

    async with httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=10.0) as client:
        print(f"[{_ts()}] Checking /health/live")
        code, payload = await _get_json(client, "/health/live")
        print(f"  -> {code} {payload}")
        if code != 200:
            ok = False

        print(f"[{_ts()}] Checking /health/ready")
        code, payload = await _get_json(client, "/health/ready")
        print(f"  -> {code} {payload}")
        if require_ready and code != 200:
            ok = False

        if headers:
            print(f"[{_ts()}] Checking /exchanges/status")
            code, payload = await _get_json(client, "/exchanges/status", headers=headers)
            print(f"  -> {code} {payload}")
            if code != 200:
                ok = False

        if duration_s > 0:
            print(f"[{_ts()}] Monitoring readiness for {duration_s}s")
            deadline = asyncio.get_event_loop().time() + duration_s
            while asyncio.get_event_loop().time() < deadline:
                await asyncio.sleep(5)
                code, payload = await _get_json(client, "/health/ready")
                print(f"  -> {code} {payload}")
                if require_ready and code != 200:
                    ok = False

    if ok:
        print(f"[{_ts()}] PASS: live smoke checks succeeded")
        return 0

    print(f"[{_ts()}] FAIL: one or more checks failed")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Live smoke test for reconciliation backend")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Backend base URL")
    parser.add_argument(
        "--api-key",
        default=os.getenv("READONLY_API_KEY", ""),
        help="Readonly API key for protected endpoints (defaults to READONLY_API_KEY env var)",
    )
    parser.add_argument("--duration-s", type=int, default=30, help="Monitor duration in seconds")
    parser.add_argument(
        "--allow-degraded",
        action="store_true",
        help="Do not fail if /health/ready returns non-200",
    )
    args = parser.parse_args()

    return asyncio.run(
        run(
            base_url=args.base_url,
            api_key=args.api_key or None,
            duration_s=max(args.duration_s, 0),
            require_ready=not args.allow_degraded,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
