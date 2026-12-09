from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import requests

from .models import TaskDraft

NOTION_VERSION = "2022-06-28"
API_ROOT = "https://api.notion.com/v1"

_TEXT_LIMIT = 1800
_RAW_TEXT_LIMIT = 8000
_CHILDREN_LIMIT = 90


class NotionError(RuntimeError):
    """Raised when a Notion API call fails."""


def _chunks(text: str, size: int = _TEXT_LIMIT) -> list[str]:
    if not text:
        return [""]
    return [text[i : i + size] for i in range(0, len(text), size)]


def _rich_text(text: str, *, bold: bool = False, color: str | None = None) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for chunk in _chunks(text)[:100]:
        item: dict[str, Any] = {"type": "text", "text": {"content": chunk}}
        annotations = {}
        if bold:
            annotations["bold"] = True
        if color:
            annotations["color"] = color
        if annotations:
            item["annotations"] = annotations
        items.append(item)
    return items


def _paragraph(text: str, *, bold: bool = False, color: str | None = None) -> dict[str, Any]:
    return {
        "object": "block",
        "type": "paragraph",
        "paragraph": {"rich_text": _rich_text(text, bold=bold, color=color)},
    }


class NotionTasks:
    def __init__(self, api_key: str, database_id: str, session: requests.Session | None = None):
        if not api_key or not database_id:
            raise NotionError("Notion API key or database ID is missing.")
        self.api_key = api_key.strip()
        self.database_id = database_id.strip()
        self.session = session or requests.Session()

    def _request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        # Retry reads on transient network errors. Writes are never retried
        # automatically because a lost response could mean a duplicate page.
        attempts = 2 if method == "GET" else 1
        response: requests.Response | None = None
        for attempt in range(attempts):
            try:
                response = self.session.request(
                    method,
                    f"{API_ROOT}{path}",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Notion-Version": NOTION_VERSION,
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=60 if method == "POST" else 30,
                )
                break
            except requests.RequestException as exc:
                if attempt + 1 == attempts:
                    raise NotionError(f"Could not reach Notion: {exc}") from exc
                time.sleep(0.5)

        if response is None:
            raise NotionError("Notion request did not return a response.")

        if not response.ok:
            try:
                detail = response.json().get("message") or response.text
            except ValueError:
                detail = response.text
            hints = {
                401: "Invalid API key. Check .streamlit/secrets.toml.",
                404: "Database not found. Make sure the integration is connected to this database.",
            }
            hint = hints.get(response.status_code, "")
            raise NotionError(f"{hint} Notion returned {response.status_code}: {detail}".strip())

        return response.json()

    def get_database(self) -> dict[str, Any]:
        return self._request("GET", f"/databases/{self.database_id}")

    def database_title(self) -> str:
        db = self.get_database()
        return "".join(part.get("plain_text", "") for part in db.get("title", [])) or "Untitled database"

    def create_task(self, draft: TaskDraft, raw_text: str) -> dict[str, Any]:
        schema = self.get_database().get("properties", {})

        title_prop = next(
            (name for name, prop in schema.items() if prop.get("type") == "title"), None
        )
        if not title_prop:
            raise NotionError("The target database has no title property.")

        properties: dict[str, Any] = {
            title_prop: {"title": _rich_text(draft.title[:200])}
        }

        status_prop = next(
            (name for name, prop in schema.items() if prop.get("type") == "status"), None
        )
        if status_prop:
            options = schema[status_prop].get("status", {}).get("options", [])
            option = next(
                (item["name"] for item in options if item["name"].lower() == "not started"),
                options[0]["name"] if options else None,
            )
            if option:
                properties[status_prop] = {"status": {"name": option}}

        date_prop = next(
            (name for name, prop in schema.items() if prop.get("type") == "date"), None
        )
        if date_prop and draft.due_date:
            properties[date_prop] = {"date": {"start": draft.due_date}}

        callout_color = {
            "High": "red_background",
            "Medium": "yellow_background",
            "Low": "gray_background",
        }[draft.priority]
        meta_lines = [
            f"Priority: {draft.priority}",
            f"Assignee: {draft.assignee or 'Unassigned'}",
            f"Due date: {draft.due_date or 'Not set'}",
        ]

        children: list[dict[str, Any]] = [
            {
                "object": "block",
                "type": "callout",
                "callout": {
                    "rich_text": _rich_text(draft.summary),
                    "color": callout_color,
                },
            },
            {
                "object": "block",
                "type": "heading_2",
                "heading_2": {"rich_text": _rich_text("Task details")},
            },
        ]
        children.extend(
            {
                "object": "block",
                "type": "bulleted_list_item",
                "bulleted_list_item": {"rich_text": _rich_text(line)},
            }
            for line in meta_lines
        )
        children.extend(
            [
                {
                    "object": "block",
                    "type": "heading_2",
                    "heading_2": {"rich_text": _rich_text("Original request")},
                }
            ]
        )

        clipped = raw_text.strip()[:_RAW_TEXT_LIMIT]
        if len(raw_text.strip()) > _RAW_TEXT_LIMIT:
            clipped += "\n\n(Original content was too long and has been truncated.)"
        for chunk in _chunks(clipped):
            if len(children) >= _CHILDREN_LIMIT:
                break
            children.append(
                {
                    "object": "block",
                    "type": "quote",
                    "quote": {"rich_text": _rich_text(chunk)},
                }
            )

        created_at = datetime.now().strftime("%Y-%m-%d %H:%M")
        children.append(_paragraph(f"Created automatically by AI Task Assistant · {created_at}", color="gray"))

        page = self._request(
            "POST",
            "/pages",
            {
                "parent": {"database_id": self.database_id},
                "properties": properties,
                "children": children,
            },
        )
        return {
            "id": page["id"],
            "url": page.get("url", ""),
            "title": draft.title,
        }
