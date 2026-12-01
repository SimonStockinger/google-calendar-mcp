from unittest.mock import MagicMock, patch

import pytest
from fastmcp import Client
from googleapiclient.errors import HttpError

from server import mcp


def _mock_google_service():
    service = MagicMock()
    service.events().list().execute.return_value = {
        "items": [
            {
                "id": "event_42",
                "summary": "Tutorial",
                "start": {"dateTime": "2026-12-02T10:00:00+01:00"},
                "end": {"dateTime": "2026-12-02T11:00:00+01:00"},
            }
        ]
    }
    service.events().get().execute.return_value = {
        "id": "event_42",
        "summary": "Tutorial",
        "description": "First Tutorial",
        "location": "Room 236",
        "start": {"dateTime": "2026-12-02T10:00:00+01:00"},
        "end": {"dateTime": "2026-12-02T11:00:00+01:00"},
        "attendees": [{"email": "test@example.com"}],
        "htmlLink": "https://calendar.google.com/event?eid=event_42",
    }
    service.events().insert().execute.return_value = {
        "id": "event_420",
        "summary": "Lecture",
        "start": {"dateTime": "2026-12-02T09:30:00+01:00"},
        "end": {"dateTime": "2026-12-02T10:00:00+01:00"},
        "htmlLink": "https://calendar.google.com/event?eid=event_420",
    }
    return service


@pytest.mark.asyncio
async def test_mcp_tool_chain():
    mock_service = _mock_google_service()

    with patch("server.get_calendar_service", return_value=mock_service):
        async with Client(mcp) as client:
            tools = await client.list_tools()
            tool_names = {t.name for t in tools}
            assert tool_names == {"search_events", "get_event", "create_event"}

            search_res = await client.call_tool("search_events", {"query": "Lecture"})
            assert "event_42" in str(search_res)

            detail_res = await client.call_tool("get_event", {"event_id": "event_42"})
            assert "Room 236" in str(detail_res)

            create_res = await client.call_tool(
                "create_event",
                {
                    "summary": "Lecture",
                    "start_time": "2026-12-02T09:30:00+01:00",
                    "end_time": "2026-12-02T10:00:00+01:00",
                },
            )
            assert "event_420" in str(create_res)


@pytest.mark.asyncio
async def test_mcp_nonexistent_event_error():
    mock_service = _mock_google_service()
    resp = MagicMock(status=404)
    mock_service.events().get().execute.side_effect = HttpError(resp=resp, content=b"Not Found")

    with patch("server.get_calendar_service", return_value=mock_service):
        async with Client(mcp) as client:
            with pytest.raises(Exception) as exc_info:
                await client.call_tool("get_event", {"event_id": "nonexistent_id"})
            assert "Failed to get event" in str(exc_info.value)
