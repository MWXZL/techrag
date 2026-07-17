from datetime import UTC, datetime
from uuid import uuid4

from backend.app.db.models import Message
from backend.app.memory.service import build_summary_prompt


def test_summary_prompt_preserves_previous_summary_and_message_roles() -> None:
    messages = [
        Message(
            id=uuid4(),
            session_id=uuid4(),
            role="user",
            content="工具调用超时",
            citations=[],
            created_at=datetime.now(UTC),
        ),
        Message(
            id=uuid4(),
            session_id=uuid4(),
            role="assistant",
            content="先检查 Worker 配置",
            citations=[],
            created_at=datetime.now(UTC),
        ),
    ]

    prompt = build_summary_prompt("已经确认版本为 2.1", messages)

    assert "已经确认版本为 2.1" in prompt
    assert "user: 工具调用超时" in prompt
    assert "assistant: 先检查 Worker 配置" in prompt
