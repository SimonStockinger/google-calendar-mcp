from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = ["https://www.googleapis.com/auth/calendar"]
BASE_DIR = Path(__file__).resolve().parent

mcp = FastMCP(name="google-calendar")


def get_calendar_service():
    """Authenticate via local OAuth Desktop credentials and return a Calendar API client."""
    creds_path = Path(os.environ.get("GOOGLE_CREDENTIALS_PATH", BASE_DIR / "credentials.json"))
    token_path = Path(os.environ.get("GOOGLE_TOKEN_PATH", BASE_DIR / "token.json"))

    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not creds_path.exists():
                raise ToolError(
                    f"Missing OAuth credentials file at {creds_path}. "
                    "Set GOOGLE_CREDENTIALS_PATH or place credentials.json in assignment2/."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json())

    return build("calendar", "v3", credentials=creds)


@mcp.tool(annotations={"readOnlyHint": True})
def search_events(
    query: str | None = None,
    time_min: str | None = None,
    max_results: int = 10,
    calendar_id: str = "primary",
) -> list[dict]:
    """Search upcoming events on Google Calendar and return matching events with their event_id."""
    service = get_calendar_service()
    effective_time_min = time_min or datetime.now(timezone.utc).isoformat()
    try:
        response = (
            service.events()
            .list(
                calendarId=calendar_id,
                q=query,
                timeMin=effective_time_min,
                maxResults=max_results,
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )
    except HttpError as err:
        raise ToolError(f"Failed to search events: {err}") from err

    return [
        {
            "event_id": ev["id"],
            "summary": ev.get("summary", "(No title)"),
            "start": ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date"),
            "end": ev.get("end", {}).get("dateTime") or ev.get("end", {}).get("date"),
        }
        for ev in response.get("items", [])
    ]


@mcp.tool(annotations={"readOnlyHint": True})
def get_event(
    event_id: str,
    calendar_id: str = "primary",
) -> dict:
    """Get details for a calendar event from event_id"""
    service = get_calendar_service()
    try:
        ev = service.events().get(calendarId=calendar_id, eventId=event_id).execute()
    except HttpError as err:
        raise ToolError(f"Failed to get event '{event_id}': {err}") from err

    return {
        "event_id": ev["id"],
        "summary": ev.get("summary", "(No title)"),
        "description": ev.get("description", ""),
        "location": ev.get("location", ""),
        "start": ev.get("start", {}).get("dateTime") or ev.get("start", {}).get("date"),
        "end": ev.get("end", {}).get("dateTime") or ev.get("end", {}).get("date"),
        "attendees": [a.get("email") for a in ev.get("attendees", [])],
        "html_link": ev.get("htmlLink", ""),
    }


@mcp.tool(annotations={"readOnlyHint": False})
def create_event(
    summary: str,
    start_time: str,
    end_time: str,
    description: str = "",
    calendar_id: str = "primary",
) -> dict:
    """Create a new event on Google Calendar."""
    service = get_calendar_service()
    event_body = {
        "summary": summary,
        "description": description,
        "start": {"dateTime": start_time},
        "end": {"dateTime": end_time},
    }
    try:
        created = service.events().insert(calendarId=calendar_id, body=event_body).execute()
    except HttpError as err:
        raise ToolError(f"Failed to create event: {err}") from err

    return {
        "event_id": created["id"],
        "summary": created.get("summary", summary),
        "start": created["start"].get("dateTime"),
        "end": created["end"].get("dateTime"),
        "html_link": created.get("htmlLink", ""),
    }


if __name__ == "__main__":
    mcp.run(transport="stdio")
