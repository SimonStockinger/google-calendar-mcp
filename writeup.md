# Week 2 Write-up

## Part I: Implement the Server

**API chosen**, and why:
*Google Calendar API* was chosen for this assignment because I already have previous experiences in working with Google APIs and OAuth. 
Additionally I found interest in the applicability for my personal use with this MCP intergation.

**How to run it** (one command):

> `uv run python server.py`

> `claude mcp add google-calendar -- uv run python server.py`

| Tool | What it does | Read/Write | Composes with |
|---|---|---|---|
| `search_events` | Searches events on the primary calendar and returns compact event summaries with `event_id`. | Read | Provides `event_id` to `get_event` and schedule/availability context to `create_event`. |
| `get_event` | Retrieves full metadata for a specific event identified by its `event_id`. | Read | Takes `event_id` from `search_events` or `create_event`. |
| `create_event` | Creates a new event on Google Calendar and returns its `event_id` and `html_link`. | Write | Uses context from `search_events` and `get_event`. Its returned `event_id` can be passed to `get_event`. |


## Part II: Agent ergonomics and design principles

For each tool, explain how you addressed each design principle (or, where applicable) from the assignment. Include code excerpts and explain why each choice helps the agent use the tool correctly. Add another table if you implement more than three tools.



### Tool 1: `search_events`
| Design principle | How it is addressed and why |
|---|---|
| Inputs | Uses typed parameters with sensible defaults (`query: str \| None = None`, `time_min: str \| None = None`, `max_results: int = 10`, `calendar_id: str = "primary"`), defaulting `time_min` to `datetime.now(timezone.utc).isoformat()` so the agent does not have to compute the current UTC timestamp just to list upcoming events. |
| Outputs | Strips the verbose Google Calendar Event resource down to `{event_id, summary, start, end}`, normalizing `dateTime` (timed events) and `date` (all-day events) into consistent fields and saving context tokens. |
| Descriptions | Docstring (`"""Search upcoming events on a Google Calendar and return matching events with their event_id."""`) explicitly names `event_id` so the agent knows this tool produces the identifier needed by `get_event`. |
| Errors | Catches `googleapiclient.errors.HttpError` and raises a structured `ToolError(f"Failed to search events: {err}")` instead of leaking an unhandled Python traceback over stdio. |
| Writes | Annotated with `@mcp.tool(annotations={"readOnlyHint": True})` so the MCP client knows searching is safe and does not mutate calendar state. |

### Tool 2: `get_event`
| Design principle | How it is addressed and why |
|---|---|
| Inputs | Requires `event_id: str` while defaulting `calendar_id: str = "primary"`, minimizing required arguments for the common single-calendar case. |
| Outputs | Returns only actionable event details (`event_id`, `summary`, `description`, `location`, `start`, `end`, `attendees` email list, and `html_link`), omitting internal etags, recurrence metadata, and creator/organizer blobs. |
| Descriptions | Docstring (`"""Retrieve full details for a single calendar event using an event_id from search_events."""`) explicitly states where `event_id` comes from so the agent chains `search_events` first rather than guessing IDs. |
| Errors | Wraps `HttpError` in `ToolError(f"Failed to get event '{event_id}': {err}")`, surfacing HTTP 404/403 status details cleanly so the agent knows the lookup failed and can pivot to `search_events` or ask the user. |
| Writes | Annotated with `@mcp.tool(annotations={"readOnlyHint": True})` to signal a pure read operation. |


### Tool 3: `create_event`
| Design principle | How it is addressed and why |
|---|---|
| Inputs | Requires only the three essential fields (`summary: str`, `start_time: str`, `end_time: str`) with sensible defaults for `description: str = ""` and `calendar_id: str = "primary"`. |
| Outputs | Returns `{event_id, summary, start, end, html_link}` so the agent can confirm the scheduled time, provide a clickable link, or pass `event_id` back into `get_event`. |
| Descriptions | Clearly states the tool's state-changing purpose (`"""Create a new event on Google Calendar."""`) and uses unambiguous parameter names (`start_time`, `end_time`) mapped to Google's `dateTime` fields. |
| Errors | Catches `HttpError` (such as invalid RFC3339 timestamps or reversed time ranges) and raises `ToolError(f"Failed to create event: {err}")` with the API's validation reason so the agent can correct its timestamp format and retry. |
| Writes | Explicitly marked with `@mcp.tool(annotations={"readOnlyHint": False})` so the client/user can distinguish state-modifying writes from read-only queries. |



**Tool definitions improvements:** Briefly reflect on your intial tool definitions, how often adaptations were required, and what misuse you observed (if any).

Initially a three-tool interface with `search_events`, `get_event`, `create_event` that only needed small changes during testing. Making `search_events`'s docstring state that it returns `event_id` values consumed by `get_event`, and adding `annotations={"readOnlyHint": False}` to `create_event` to separate writes from reads. In the test prompts, Claude Code chained the tools without misusing parameters or fabricating IDs.

## Part III: Integrate, demonstrate, and test

**Session transcript:** 
*Prompt*:
> Search my Calendar to list all of the events on this weeks Thursday. Add a new event "Christmas Dinner" right 3 hours after the last entry

*Output*:
```markdown
  Called google-calendar

Thursday 3 Dec has one event: GKI, 12:00–13:00. It ends at 13:00, so the dinner starts at 16:00.

  Called google-calendar

I added "Christmas Dinner" on Thursday, 3 December 2026, from 16:00 to 18:00 (open in Google Calendar ([REDACTED: Link to Calendar Event]).

Your Thursday:

┌─────────────┬────────────────────────┐
│    Time     │         Event          │
├─────────────┼────────────────────────┤
│ 12:00–13:00 │ GKI                    │
├─────────────┼────────────────────────┤
│ 16:00–18:00 │ Christmas Dinner (new) │
└─────────────┴────────────────────────┘

GKI was the only thing already in your calendar that day. It ends at 13:00, so the dinner starts 3 hours later at 16:00. You didn't give a length, so I made it 2 hours. Tell me if you want a different end time.
```

**Handled failure:** What you provoked, the error, and the agent's next action:

Asked the Agent to List details for an non-existing `event_id`. Claude passed the initialy Request Error message from Google Calender through. 
It also tried to correct human errors by offering to check existing events with a similar summary to the `event_id`.

*Prompt*:

> Please list details for the event with the event_id "surprice0party42"

*Output*:

```markdown
  Called google-calendar · 1 failed

There's no event with the ID suprice0party42 in your primary calendar. Google Calendar returned 404 Not Found.

Some possible reasons:
- A typo in the ID. "suprice" might be meant as "surprise".
- It's in a different calendar. I only checked primary. If you give me another calendar ID, I can look there.
- The ID was made up as a test. In that case, the server reported the missing event correctly instead of crashing.

I can also search your events for "party" or "surprise" to find the real ID. The upcoming list already has [REDACTED: Some Calender entrys].
```

**Protocol-level test:** What it covers, any API mocks, and how to run it:
`./test_server.py` invokes the server over the MCP protocol with `fastmcp.Client(mcp)` (`list_tools` and `call_tool`), using `server.get_calendar_service` with a mocked Google Calendar client. It tests the tool discovery and the chained workflow `search_events` -> `get_event` -> `create_event`, and `HttpError` (404) handling when `get_event` is called with an non-existent `event_id`. 

Run with: `uv run pytest -v`.
