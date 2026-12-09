import os
import time
from datetime import datetime
from typing import Literal

import streamlit as st

from task_agent.extractor import ExtractionError, extract_task
from task_agent.models import TaskDraft
from task_agent.notion_store import NotionError, NotionTasks
from task_agent.samples import DEFAULT_SAMPLE, SAMPLES

st.set_page_config(page_title="AI Task Assistant", layout="wide")

PRIORITY_COLORS: dict[str, Literal["red", "orange", "green"]] = {
    "High": "red",
    "Medium": "orange",
    "Low": "green",
}
PRIORITY_ICONS = {
    "High": ":material/priority_high:",
    "Medium": ":material/drag_handle:",
    "Low": ":material/low_priority:",
}


def _secret(section: str, key: str, env_var: str = "", default: str = "") -> str:
    try:
        value = st.secrets.get(section, {}).get(key, "")
    except Exception:
        value = ""
    return str(value or os.getenv(env_var, default) or default).strip()


NOTION_API_KEY = _secret("notion", "api_key", "NOTION_API_KEY")
NOTION_DATABASE_ID = _secret("notion", "database_id", "NOTION_DATABASE_ID")
DEEPSEEK_SECRET_KEY = _secret("deepseek", "api_key", "DEEPSEEK_API_KEY")
DEEPSEEK_MODEL = _secret("deepseek", "model", "DEEPSEEK_MODEL", "deepseek-chat")
DEEPSEEK_BASE_URL = _secret(
    "deepseek", "base_url", "DEEPSEEK_BASE_URL", "https://api.deepseek.com"
)

st.session_state.setdefault("raw_text", DEFAULT_SAMPLE)
st.session_state.setdefault("run", None)


@st.cache_resource(show_spinner=False)
def get_notion(api_key: str, database_id: str) -> NotionTasks:
    return NotionTasks(api_key, database_id)


@st.cache_data(ttl=300, show_spinner=False)
def load_database_info(api_key: str, database_id: str) -> dict:
    try:
        title = NotionTasks(api_key, database_id).database_title()
        return {"title": title, "error": None}
    except NotionError as exc:
        return {"title": None, "error": str(exc)}


def _apply_sample() -> None:
    picked = st.session_state.get("sample_pick")
    if picked in SAMPLES:
        st.session_state.raw_text = SAMPLES[picked]


def _run_pipeline(raw_text: str, deepseek_key: str, notion: NotionTasks) -> dict:
    run = {
        "raw_text": raw_text,
        "draft": None,
        "notion": None,
        "error": None,
        "stage": "running",
        "extract_seconds": None,
        "write_seconds": None,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }

    with st.status("Agent is working…", expanded=True) as status:
        st.write(":material/psychology: Calling DeepSeek to extract structured fields")
        started = time.perf_counter()
        try:
            draft = extract_task(
                raw_text,
                api_key=deepseek_key,
                model=DEEPSEEK_MODEL,
                base_url=DEEPSEEK_BASE_URL,
            )
        except ExtractionError as exc:
            run.update(stage="extract_failed", error=str(exc))
            status.update(label="Extraction failed", state="error", expanded=True)
            return run

        run["draft"] = draft
        run["extract_seconds"] = time.perf_counter() - started
        st.write(f"Identified: **{draft.title}** · {draft.priority} priority")

        st.write(":material/note_add: Creating the task page in Notion")
        started = time.perf_counter()
        try:
            result = notion.create_task(draft, raw_text)
        except NotionError as exc:
            run.update(stage="write_failed", error=str(exc))
            status.update(label="Notion write failed", state="error", expanded=True)
            return run

        run["notion"] = result
        run["write_seconds"] = time.perf_counter() - started
        run["stage"] = "created"
        status.update(label="Task created", state="complete", expanded=False)

    return run


def _field_card(label: str, value: str) -> None:
    with st.container(border=True):
        st.caption(label)
        st.markdown(f"**{value}**")


def _render_empty_state() -> None:
    with st.container(border=True):
        st.subheader("Result", icon=":material/receipt_long:")
        st.caption(
            "After you submit, this panel shows the extracted fields, the write result, "
            "and a link to the created record."
        )
        st.space("small")
        st.markdown(
            ":material/edit_note: **Paste the source** — Drop in an email, chat log, or feature request\n\n"
            ":material/psychology: **Agent parses it** — DeepSeek extracts title, priority, due date, and assignee\n\n"
            ":material/note_add: **Automatic write** — Create a task record in the Notion database\n\n"
            ":material/check_circle: **Status report** — Show success or failure details plus the record link"
        )


def _render_result(run: dict, notion: NotionTasks | None) -> None:
    draft: TaskDraft | None = run.get("draft")

    if run["stage"] == "extract_failed":
        st.error(run["error"], title="Extraction failed", icon=":material/error:")
        st.caption(
            "Check the DeepSeek API key and network connection, or adjust the input and try again."
        )
        return

    if draft is None:
        st.error("Missing extraction result. Please submit again.", title="Cannot show result")
        return

    if run["stage"] == "created":
        st.success(
            f'Task "{draft.title}" has been written to Notion.',
            title="Created",
            icon=":material/check_circle:",
        )
    elif run["stage"] == "write_failed":
        st.error(
            run["error"],
            title="Extracted, but the Notion write failed",
            icon=":material/sync_problem:",
        )

    st.subheader("Parsed fields", icon=":material/psychology:")
    first, second = st.columns(2, gap="small")
    with first:
        _field_card("Title", draft.title)
    with second:
        with st.container(border=True):
            st.caption("Priority")
            st.badge(
                draft.priority,
                icon=PRIORITY_ICONS[draft.priority],
                color=PRIORITY_COLORS[draft.priority],
            )
    third, fourth = st.columns(2, gap="small")
    with third:
        _field_card("Due date", draft.due_date or "Not set")
    with fourth:
        _field_card("Assignee", draft.assignee or "Unassigned")

    with st.container(border=True):
        st.caption("Summary")
        st.write(draft.summary)

    if run["stage"] == "created" and run["notion"].get("url"):
        st.link_button(
            "Open task in Notion",
            run["notion"]["url"],
            icon=":material/open_in_new:",
            width="stretch",
        )

    if run["stage"] == "write_failed" and notion is not None:
        if st.button(
            "Retry Notion write",
            icon=":material/refresh:",
            type="primary",
            width="stretch",
        ):
            with st.status("Retrying the write…", expanded=True) as status:
                st.write(f"Writing task: **{draft.title}**")
                try:
                    run["notion"] = notion.create_task(draft, run["raw_text"])
                except NotionError as exc:
                    status.update(label="Retry failed", state="error")
                    st.session_state.run = run | {"error": str(exc)}
                else:
                    status.update(label="Task created", state="complete")
                    st.session_state.run = run | {"stage": "created", "error": None}
                st.rerun()

    with st.expander("Processing details", icon=":material/timeline:"):
        if run["extract_seconds"] is not None:
            st.markdown(
                f":material/check_circle: **DeepSeek extraction** · {run['extract_seconds']:.1f} s"
            )
        if run["write_seconds"] is not None:
            st.markdown(
                f":material/check_circle: **Notion write** · {run['write_seconds']:.1f} s"
            )
        st.caption(f"Processed at {run['created_at']} · Model: {DEEPSEEK_MODEL}")

    with st.expander("View source text", icon=":material/article:"):
        st.code(run["raw_text"], language=None, wrap_lines=True)


with st.sidebar:
    st.subheader("Connections", icon=":material/cable:")
    notion: NotionTasks | None = None
    if NOTION_API_KEY and NOTION_DATABASE_ID:
        notion = get_notion(NOTION_API_KEY, NOTION_DATABASE_ID)
        db_info = load_database_info(NOTION_API_KEY, NOTION_DATABASE_ID)
        with st.container(border=True):
            if db_info["error"]:
                st.badge("Connection failed", icon=":material/error:", color="red")
                st.caption(db_info["error"])
            else:
                st.badge("Connected", icon=":material/check_circle:", color="green")
                st.caption(f"Target database: {db_info['title']}")
        if st.button("Check again", icon=":material/refresh:", width="stretch"):
            load_database_info.clear()
            st.rerun()
    else:
        st.warning("Notion is not configured yet.", icon=":material/warning:")
        st.code(
            "[notion]\napi_key = \"ntn_...\"\ndatabase_id = \"...\"",
            language="toml",
        )
        st.caption("Add credentials to .streamlit/secrets.toml, then refresh the page.")

    st.subheader("DeepSeek", icon=":material/memory:")
    if DEEPSEEK_SECRET_KEY:
        st.badge("Configured", icon=":material/check_circle:", color="green")
        st.caption(f"Model: {DEEPSEEK_MODEL}")
    else:
        st.text_input(
            "API key",
            type="password",
            key="deepseek_key_input",
            placeholder="sk-...",
            help="You can also set [deepseek] api_key in .streamlit/secrets.toml",
        )

    st.space("medium")
    st.caption("Credentials are stored only in the local secrets file or this session.")

deepseek_key = DEEPSEEK_SECRET_KEY or st.session_state.get("deepseek_key_input", "")

st.title("AI Task Assistant")
st.caption(
    "Paste a customer email, chat log, or request document. DeepSeek extracts the key "
    "details and creates a task in Notion automatically."
)
st.markdown(
    ":blue-badge[1 · Paste text] → :blue-badge[2 · Agent parses] → "
    ":blue-badge[3 · Write to Notion] → :green-badge[4 · Result]"
)

left, right = st.columns([0.46, 0.54], gap="large")

with left:
    with st.container(border=True):
        st.subheader("Source text", icon=":material/edit_note:")
        st.pills(
            "Try an example",
            list(SAMPLES),
            key="sample_pick",
            on_change=_apply_sample,
        )
        st.text_area(
            "Email or chat content",
            key="raw_text",
            height=330,
            placeholder="Paste a customer email, chat log, meeting notes, or product request…",
            label_visibility="collapsed",
        )
        st.caption(f"{len(st.session_state.raw_text.strip())} characters")
        submitted = st.button(
            "Parse and create task",
            type="primary",
            icon=":material/auto_awesome:",
            width="stretch",
            disabled=not st.session_state.raw_text.strip(),
        )
        if not deepseek_key:
            st.caption("Enter a DeepSeek API key in the sidebar to enable parsing.")

with right:
    if submitted:
        if not deepseek_key:
            st.error(
                "Enter a DeepSeek API key in the sidebar first.",
                title="Missing DeepSeek configuration",
                icon=":material/key_off:",
            )
        elif notion is None:
            st.error(
                "Configure the Notion API key and database ID in .streamlit/secrets.toml first.",
                title="Missing Notion configuration",
                icon=":material/key_off:",
            )
        else:
            st.session_state.run = _run_pipeline(
                st.session_state.raw_text.strip(), deepseek_key, notion
            )

    if st.session_state.run is None:
        _render_empty_state()
    else:
        _render_result(st.session_state.run, notion)
