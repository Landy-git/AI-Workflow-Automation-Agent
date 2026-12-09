import re
from datetime import date, datetime

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from .models import TaskDraft
from .prompts import HUMAN_PROMPT, SYSTEM_PROMPT


class ExtractionError(RuntimeError):
    """Raised when DeepSeek cannot extract a task draft."""


def _weekday_name(value: date) -> str:
    names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    return names[value.weekday()]


def normalize_due_date(value: str | None) -> str | None:
    """Normalize a model-provided date to ISO format; return None when unparseable."""
    if not value:
        return None
    text = value.strip()
    if text.lower() in {"null", "none", "n/a", "not mentioned", "unknown", "tbd"}:
        return None

    match = re.search(r"(\d{4})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{1,2})", text)
    if not match:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3))).isoformat()
    except ValueError:
        return None


def extract_task(
    raw_text: str,
    *,
    api_key: str,
    model: str = "deepseek-chat",
    base_url: str = "https://api.deepseek.com",
) -> TaskDraft:
    today = datetime.now().date()
    llm = ChatOpenAI(
        model=model,
        api_key=api_key,
        base_url=base_url,
        temperature=0,
        timeout=60,
        max_retries=2,
    )
    chain = (
        ChatPromptTemplate.from_messages(
            [("system", SYSTEM_PROMPT), ("human", HUMAN_PROMPT)]
        )
        | llm.with_structured_output(TaskDraft, method="function_calling")
    )

    try:
        draft = chain.invoke(
            {
                "today": today.isoformat(),
                "weekday": _weekday_name(today),
                "raw_text": raw_text.strip(),
            }
        )
    except Exception as exc:  # noqa: BLE001 - surface a readable error in the UI
        raise ExtractionError(f"DeepSeek extraction failed: {exc}") from exc

    if not isinstance(draft, TaskDraft):
        raise ExtractionError("DeepSeek returned an unrecognized structured result.")

    draft.title = draft.title.strip()[:80] or raw_text.strip().splitlines()[0][:40]
    draft.summary = draft.summary.strip() or draft.title
    draft.due_date = normalize_due_date(draft.due_date)
    draft.assignee = (draft.assignee or "").strip() or None
    return draft
