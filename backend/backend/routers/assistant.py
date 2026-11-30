import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Query, Request

from backend.assistant.agent import run_agent

router = APIRouter()

PER_VISITOR = (3, 60)  # 3 questions per minute per visitor
OVERALL = (6, 60)  # 6 questions per minute for everyone

_hits = defaultdict(deque)


def _allow(key, limit, window):
    now = time.time()
    hits = _hits[key]

    while hits and now - hits[0] > window:
        hits.popleft()

    if len(hits) >= limit:
        return False

    hits.append(now)
    return True


@router.get("")
async def ask(request: Request, q: str = Query(min_length=1, max_length=500)):
    visitor = request.headers.get("x-real-ip") or (
        request.client.host if request.client else "unknown"
    )

    if not (
        _allow(("visitor", visitor), *PER_VISITOR) and _allow("all", *OVERALL)
    ):
        raise HTTPException(429, "Too many questions. Try again in a minute.")

    try:
        return await run_agent(q)
    except Exception as exc:
        response = getattr(exc, "response", None)
        if response is not None and response.status_code == 429:
            raise HTTPException(
                429, "The AI model is busy. Try again in a few seconds."
            )
        raise HTTPException(502, f"{type(exc).__name__}: {exc}")
