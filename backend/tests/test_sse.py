import json
from uuid import uuid4

import pytest

from backend.app.api.chat import (
    _acquire_session_generation,
    _release_session_generation,
    _sse,
    _text_chunks,
)
from backend.app.core.errors import AppError


def test_sse_event_has_named_event_and_json_data() -> None:
    event = _sse("token", {"content": "超时"})
    lines = event.strip().splitlines()

    assert lines[0] == "event: token"
    assert json.loads(lines[1].removeprefix("data: ")) == {"content": "超时"}


def test_text_chunks_can_be_reassembled_without_loss() -> None:
    text = "A sufficiently long streamed response."
    assert "".join(_text_chunks(text, size=7)) == text


@pytest.mark.asyncio
async def test_session_allows_only_one_generation_at_a_time() -> None:
    session_id = uuid4()
    lock = await _acquire_session_generation(session_id)

    with pytest.raises(AppError) as captured:
        await _acquire_session_generation(session_id)
    assert captured.value.code == "SESSION_GENERATION_IN_PROGRESS"

    _release_session_generation(session_id, lock)
    next_lock = await _acquire_session_generation(session_id)
    _release_session_generation(session_id, next_lock)
