"""REST endpoints of the guided test in the simulator."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from skydeck.simtest import Answer, SimTest

router = APIRouter(prefix="/api/simtest")


def _test(request: Request) -> SimTest:
    return request.app.state.simtest


@router.get("")
async def get_test(request: Request) -> dict[str, Any]:
    """Return the test results of the current aircraft."""
    return _test(request).snapshot()


class AnswerBody(BaseModel):
    """Request body for judging a step; null takes the answer back."""

    step: str
    answer: Answer | None
    note: str = Field("", max_length=200)


@router.put("")
async def answer(request: Request, body: AnswerBody) -> dict[str, Any]:
    """Store whether a step works."""
    try:
        _test(request).answer(body.step, body.answer, body.note)
    except KeyError as error:
        raise HTTPException(404, "No such step") from error
    except ValueError as error:
        raise HTTPException(409, str(error)) from error
    return _test(request).snapshot()


@router.delete("")
async def reset(request: Request) -> dict[str, Any]:
    """Forget the results of the current aircraft."""
    _test(request).reset()
    return _test(request).snapshot()


@router.get("/report")
async def report(request: Request) -> Response:
    """Return the results of all aircraft as a text file."""
    return Response(
        _test(request).report(),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="skydeck-test-report.txt"'},
    )
