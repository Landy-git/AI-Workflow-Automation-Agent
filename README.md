# AI Task Assistant

Turn unstructured requests into structured tasks and write them to Notion automatically.

Paste a customer email, chat log, meeting notes, or feature request. The app uses DeepSeek
function calling to extract a title, priority, due date, assignee, and summary, then creates
a task page in Notion.

## Flow

```text
Unstructured text
      |
      v
Streamlit UI
      |
      v
LangChain + DeepSeek (function calling)
      |
      v
Structured task fields
      |
      v
Notion API -> new task page
      |
      v
Success / failure status and a link to the record
```

## Features

- Extracts title, priority, due date, assignee, and summary from free-form text.
- Resolves relative dates such as "before November 27" against the current date.
- Writes a structured task page to a Notion database.
- Shows the parsed fields, processing timeline, and the created record link.
- Handles missing credentials, API failures, and Notion timeouts with readable errors.
- Offers a one-click retry when the extraction succeeds but the Notion write fails.

## Tech stack

- Streamlit
- LangChain
- DeepSeek API (`deepseek-chat`) via the OpenAI-compatible endpoint
- Notion API

## Project structure

```text
.
|-- app.py                    # Streamlit UI and workflow orchestration
|-- requirements.txt
|-- .streamlit/
|   |-- config.toml           # Theme and layout
|   `-- secrets.toml          # Local credentials (gitignored)
`-- task_agent/
    |-- models.py             # Pydantic schema for extracted fields
    |-- prompts.py            # System and input prompts
    |-- extractor.py          # DeepSeek extraction and date normalization
    |-- notion_store.py       # Notion API client and page builder
    `-- samples.py            # Example inputs shown in the UI
```

## Setup

### 1. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 2. Configure credentials

Create `.streamlit/secrets.toml`:

```toml
[notion]
api_key = "ntn_..."
database_id = "..."

[deepseek]
api_key = "sk-..."
base_url = "https://api.deepseek.com"
model = "deepseek-chat"
```

The Notion integration must be connected to the target database. See
[Notion's integration guide](https://www.notion.so/help/create-integrations-with-the-notion-api)
for details.

Alternative environment variables are supported as a fallback:

| Setting | Environment variable |
| --- | --- |
| Notion API key | `NOTION_API_KEY` |
| Notion database ID | `NOTION_DATABASE_ID` |
| DeepSeek API key | `DEEPSEEK_API_KEY` |
| DeepSeek model | `DEEPSEEK_MODEL` |
| DeepSeek base URL | `DEEPSEEK_BASE_URL` |

Note: the app reads `st.secrets` first, then environment variables. It does not load a
`.env` file automatically. If the DeepSeek key is not configured, the sidebar accepts one
for the current session.

### 3. Run the app

```powershell
python -m streamlit run app.py
```

Open http://localhost:8501. If `streamlit` is available on your PATH, `streamlit run app.py`
works as well.

## How it works

1. The UI sends the pasted text to DeepSeek through LangChain.
2. `with_structured_output(..., method="function_calling")` forces the model to return a
   validated `TaskDraft` object.
3. Dates are normalized to `YYYY-MM-DD`; invalid or missing dates become `null`.
4. The Notion client introspects the target database, maps the title, status, and date
   properties, and creates a page with the summary, task metadata, and original text.
5. The UI shows the result, timings, and a link to the new page.

## Notion field mapping

| Parsed field | Notion destination |
| --- | --- |
| Title | Database title property |
| Status | Status property, set to "Not started" when available |
| Due date | Date property |
| Priority | Page body (the sample database has no Priority property) |
| Assignee | Page body (people properties require Notion user IDs) |
| Summary | Callout block at the top of the page |
| Original text | Quote blocks under "Original request" |

If your database has different property names or a Priority field, adjust
`task_agent/notion_store.py` accordingly.

## Reliability notes

- Read requests against Notion retry once on transient network errors.
- Page creation is never retried automatically, because a lost response could mean a
  duplicate page. Use the retry button in the UI instead.
- Notion requests use a 60-second timeout for writes and 30 seconds for reads.

## Security

- Credentials live in `.streamlit/secrets.toml`, which is excluded by `.gitignore`.
- The DeepSeek key can also be entered in the sidebar; it stays in the current session.
- Never commit API keys. If a key is exposed, revoke it in Notion or DeepSeek and generate
  a new one.

## Repository

https://github.com/Landy-git/AI-Workflow-Automation-Agent
