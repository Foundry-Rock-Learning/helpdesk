# How the pieces fit together

## One ticket, start to finish

Someone fills in the form in the browser and clicks **Open ticket**.

```text
Browser (frontend/app.js)
   │  POST http://127.0.0.1:8000/api/tickets   {title, description, requester, priority}
   ▼
backend/app.py          finds the function for that URL, checks the data (models.py)
   ▼
backend/services.py     saves the ticket first, then asks for a suggestion
   │        │
   │        ▼
   │   backend/triage.py     builds the prompt: prompts/triage.md + the ticket
   │        ▼
   │   backend/llm.py        sends it to the provider: the fake rules, or a Claude model
   │        ▼
   │   backend/triage.py     parses the reply, checks it against models.Suggestion,
   │                         logs tokens and cost (prices from config/models.toml)
   ▼
backend/repository.py   runs the SQL: INSERT the ticket, UPDATE it with the suggestion
   ▼
data/helpdesk.db        the SQLite file on disk
```

The answer travels back up the same path: a database row becomes a `Ticket`, which
becomes JSON, which the browser draws as a table row with the suggestion beside it.

## Why the layers

Each layer knows one thing, so each can change without the others noticing.

| Layer | Knows about | Does not know about |
|---|---|---|
| `app.py` | URLs, status codes, JSON | SQL, prompts, the overdue rule |
| `services.py` | The rules of the helpdesk | HTTP, SQL, which provider is in use |
| `triage.py` | The prompt, and what a usable reply looks like | HTTP, SQL, the SDK |
| `llm.py` | The provider's SDK and its errors | Tickets, prompts, the database |
| `repository.py` | Tables and SQL | HTTP, the rules, the model |

Three practical results:

- The rules can be tested without a web server, and triage without a model.
- Moving from SQLite to a company database means rewriting `repository.py` only.
- Changing provider, or surviving a breaking SDK release, means editing `llm.py` only.
  A test (`tests/test_llm.py`) fails if any other file imports the SDK.

## The model is a dependency that fails

A model call goes over the network to someone else's computer, and what comes back
is text. Every one of these has happened to a real team:

| What goes wrong | What this repo does | Where |
|---|---|---|
| No key is set | Refuses to start, and says which setting | `config.py` |
| The key is rejected (mistyped, revoked) | `LLMAuthError`, naming the setting, never the value | `llm.py` |
| The provider is slow | Gives up after `timeout_seconds`: `LLMTimeoutError` | `llm.py`, `config/models.toml` |
| Too many requests, or out of credit | `LLMRateLimitError` | `llm.py` |
| The provider is down or unreachable | `LLMUnavailableError` | `llm.py` |
| The reply is not JSON, is cut off, or has the wrong shape | `BadReplyError`, saying which | `triage.py` |

Two decisions follow from that table:

- **Opening a ticket never depends on the model.** The ticket is saved first. If the
  suggestion fails, the failure is logged and the ticket simply has no suggestion.
- **Asking again is explicit.** `POST /api/tickets/{id}/triage` (the **Suggest** button)
  does let the failure out, as a 502 with the reason, so a person can see it.

The model's reply is also *checked*, even though the API is asked to hold it to a JSON
schema. The schema guarantees the shape. It does not guarantee the reply was finished
(`max_tokens`), was given at all (a refusal), or is right. Only the evals speak to "right".

## The suggestion is a suggestion

The model never changes a ticket's priority. The requester's choice is stored in
`priority` and drives the overdue rule; the model's answer is stored beside it in
`ai_priority`, `ai_category` and `ai_summary`. A person reads both and decides.

## What it costs

Every model call writes one log line:

```text
INFO backend.triage: Model call: provider=anthropic model=claude-haiku-5-5 input_tokens=927 output_tokens=58 cost_usd=0.000122 seconds=2.94
```

Cost is tokens multiplied by the prices in `config/models.toml`, the one place prices
are written down. Output tokens include the model's own thinking, which is billed too.

## Where settings come from

`backend/config.py` builds one `Settings` object at start-up, looking in this order:

1. real environment variables (how servers and CI pipelines supply values)
2. the `.env` file (how a developer's laptop supplies them)
3. defaults in the code (for everything except the secrets)

The secrets have no default. With `ADMIN_API_KEY` missing, or `LLM_PROVIDER=anthropic`
and no `ANTHROPIC_API_KEY`, the app refuses to start and says why. Failing at start-up
is easier to diagnose than a server that starts and then fails on the first ticket.

## Frontend and backend are separate programs

They run on different ports (5173 and 8000) and share nothing but the API. A browser
will not let a page from one address call an API on another unless the API lists that
page's address as allowed. That list is `FRONTEND_ORIGINS` in `.env`, and it is why the
frontend stops working if you serve it from a port that is not on the list.
