from fastapi import APIRouter, HTTPException, Query

from backend.assistant.agent import run_agent

router = APIRouter()


@router.get("")
async def ask(q: str = Query(min_length=1, max_length=500)):
    try:
        return await run_agent(q)
    except Exception as exc:
        response = getattr(exc, "response", None)
        if response is not None and response.status_code == 429:
            raise HTTPException(
                429, "The AI model is busy. Try again in a few seconds."
            )
        raise HTTPException(502, f"{type(exc).__name__}: {exc}")
