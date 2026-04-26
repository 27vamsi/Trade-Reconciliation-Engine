import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass
class CircuitBreaker:
    failure_threshold: int = 5
    recovery_timeout_seconds: int = 30
    failures: int = 0
    opened_at: datetime | None = None

    def can_execute(self) -> bool:
        if not self.opened_at:
            return True
        return datetime.now(timezone.utc) >= self.opened_at + timedelta(
            seconds=self.recovery_timeout_seconds
        )

    def on_success(self) -> None:
        self.failures = 0
        self.opened_at = None

    def on_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.opened_at = datetime.now(timezone.utc)


class AsyncTokenBucket:
    def __init__(self, rate_per_second: float, capacity: int) -> None:
        self.rate_per_second = rate_per_second
        self.capacity = capacity
        self.tokens = float(capacity)
        self.last_refill = asyncio.get_event_loop().time()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = asyncio.get_event_loop().time()
            elapsed = now - self.last_refill
            self.tokens = min(self.capacity, self.tokens + elapsed * self.rate_per_second)
            self.last_refill = now
            if self.tokens >= 1:
                self.tokens -= 1
                return
            wait_time = (1 - self.tokens) / self.rate_per_second
        await asyncio.sleep(wait_time)


async def with_retries(coro_factory, retries: int = 3, base_delay: float = 0.25):
    for attempt in range(retries + 1):
        try:
            return await coro_factory()
        except Exception:  # noqa: BLE001
            if attempt == retries:
                raise
            await asyncio.sleep(base_delay * (2**attempt))
