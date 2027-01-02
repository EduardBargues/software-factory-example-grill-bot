import json

SESSION_ID = "sess-test-abc"


def assistant_event(*content: dict[str, object], parent_tool_use_id: str | None = None) -> str:
    return json.dumps(
        {
            "type": "assistant",
            "parent_tool_use_id": parent_tool_use_id,
            "message": {"content": list(content)},
            "session_id": SESSION_ID,
        }
    )


def text_block(text: str) -> dict[str, object]:
    return {"type": "text", "text": text}


def tool_use(tool_use_id: str) -> dict[str, object]:
    return {"type": "tool_use", "id": tool_use_id, "name": "Agent", "input": {}}


def tool_result_event(tool_use_id: str, text: str) -> str:
    content = {"type": "tool_result", "tool_use_id": tool_use_id, "content": [text_block(text)]}
    return json.dumps(
        {
            "type": "user",
            "parent_tool_use_id": None,
            "message": {"role": "user", "content": [content]},
            "session_id": SESSION_ID,
        }
    )


def turn_lines(*events: str, result: str) -> list[str]:
    return [
        json.dumps({"type": "system", "subtype": "init", "session_id": SESSION_ID}),
        "",
        *events,
        json.dumps(
            {"type": "result", "subtype": "success", "session_id": SESSION_ID, "result": result}
        ),
    ]


def stream_lines(reply: str) -> list[str]:
    return turn_lines(assistant_event(text_block(reply)), result=reply)
