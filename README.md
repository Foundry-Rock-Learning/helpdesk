# Helpdesk

A small internal IT ticket board with AI triage. Staff open tickets and the support
team closes them. When a ticket is opened, a Claude model suggests a priority and a
category and writes a one-line summary. A person still decides.

Out of the box it uses a **fake model**: keyword rules that live in this repo. That
makes everything below free and offline, with no account and no API key. Switching
to a real model is one setting, covered in [Using a real model](#using-a-real-model).

## What is in this repo

```text
helpdesk/
├── backend/               the Python application
│   ├── __main__.py        start-up: "python -m backend" runs this
│   ├── main.py            builds the app from this machine's settings
│   ├── app.py             HTTP layer: URLs in, JSON out
│   ├── services.py        business rules (what "overdue" means, who may close what)
│   ├── triage.py          one ticket in, one checked AI suggestion out
│   ├── llm.py             the model provider: the ONLY file that imports the SDK
│   ├── pricing.py         turns token counts into dollars
│   ├── repository.py      data access: the only file that talks to the database
│   ├── models.py          the shape of a ticket, and of a suggestion
│   └── config.py          reads settings from .env and the environment
├── prompts/               what we say to the model, as a file you can read and review
│   └── triage.md
├── config/
│   └── models.toml        model IDs and prices, with the date they were copied
├── evals/                 is the AI any good? 40 labelled tickets and a scoring script
│   ├── tickets.jsonl
│   ├── run_eval.py
│   └── results/           where runs are written (your own runs are not committed)
├── notebooks/
│   └── eval_results.ipynb reads the eval results and charts them
├── frontend/              the web page (no build step)
├── tests/                 automated checks, run with "pytest"; none of them calls a real model
├── scripts/               one-off commands; run them from the repo root: "python -m scripts.seed_db"
├── data/                  seed_tickets.json is committed; helpdesk.db is not
├── docs/                  how the pieces fit together; what to do if a key leaks
├── .github/workflows/     the checks that run on every pull request, with no key
├── .vscode/               shared editor settings
├── requirements.txt       packages needed to run the app (exact versions)
├── requirements-dev.txt   the above, plus test, lint and notebook tools
├── environment.yml        the same environment, for conda users
├── pyproject.toml         settings for pytest and ruff
├── .env.example           the settings this app needs, with safe placeholders
└── .gitignore             what must never be committed
```

Three things you will *not* find in the repo, on purpose: `.venv/` (your private copy
of the packages), `.env` (your settings and secrets) and `data/helpdesk.db` (your data).
Each developer creates those locally in the steps below.

## Set up

You need Python 3.12 and a terminal opened in this folder. Commands are PowerShell;
the macOS/Linux version is shown where it differs.

### 1. Create an environment and install the packages

Pick **one** route.

**Route A — venv** (built into Python)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

**Route B — conda** (if your company standardises on Anaconda or Miniconda)

```powershell
conda env create -f environment.yml
conda activate helpdesk
```

Either way your prompt gains a prefix, `(.venv)` or `(helpdesk)`, and you end up with
the same package versions, because both routes install from the same requirements files.

### 2. Create your settings file

```powershell
Copy-Item .env.example .env           # macOS/Linux: cp .env.example .env
```

Open `.env` and read it; the defaults work as they are. `LLM_PROVIDER=fake` means no
real model is called and `ANTHROPIC_API_KEY` can stay empty.

### 3. Start the backend

```powershell
python -m backend
```

```text
INFO:     Will watch for changes in these directories: ['C:\\…\\helpdesk']
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Started reloader process [12264] using StatReload
2026-12-08 10:51:37,294 INFO backend.services: Loaded 5 sample tickets from seed_tickets.json
INFO:     Started server process [36144]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

Your folder, process numbers and time will differ. The "Loaded 5 sample tickets" line
appears on the first run only, when the database is created. Leave this terminal running.

Check it: open <http://127.0.0.1:8000/health>. It says which provider and model are in use.
<http://127.0.0.1:8000/docs> lists every endpoint, generated from the code (that page needs
an internet connection to load its styling; everything else here works offline).

### 4. Start the frontend

In a **second** terminal:

```powershell
python -m http.server 5173 --directory frontend
```

Open <http://localhost:5173>. You should see 4 open tickets, 2 of them overdue, and 1 closed.
Open a new ticket and it appears with an AI suggestion beside it. The sample tickets have
a **Suggest** button instead: click it to ask for one.

### 5. Send one ticket through triage, step by step

In a third terminal, with the environment active:

```powershell
python -m scripts.triage_one "Laptop will not start" "Black screen since this morning"
```

```text
1. Provider: fake   Model: fake-keyword-rules
   Prompt:   prompts/triage.md (version 785846d2)
2. What we send:
<ticket>
Title: Laptop will not start
Description: Black screen since this morning
</ticket>
3. What came back:
{"priority": "medium", "category": "hardware", "summary": "Laptop will not start"}
4. After checking: priority=medium category=hardware
   summary: Laptop will not start
5. Tokens: 435 in, 20 out   Cost: $0.000000
   Time:   0.00 s
```

The fake provider's token counts are rough guesses; a real model reports exact ones.

### 6. Measure it

```powershell
python -m evals.run_eval
```

```text
fake-keyword-rules: ...xxx...xxxxxxxx...x.xxx.xx.x....x.x.xx

model                tickets  priority  category   both  clear ambig.   $/ticket  s/ticket errors
fake-keyword-rules        40       57%       68%    45%    57%    17%   0.000000      0.00      0
```

Each dot is a ticket where the suggestion matched the label; each `x` is a miss. The
keyword rules get fewer than half fully right, which is the point: it is a baseline
for a real model to beat. Then open `notebooks/eval_results.ipynb` in VS Code, choose
the `.venv` kernel and **Run All** to see the same results as charts. `evals/README.md`
says how far to trust the numbers.

## Everyday commands

| To do this | Run |
|---|---|
| Run the tests | `pytest` |
| Check the code style | `ruff check .` |
| Format the code | `ruff format .` |
| Reset the database to the sample tickets | `python -m scripts.seed_db` |
| Triage one ticket and see every step | `python -m scripts.triage_one "TITLE" "DESCRIPTION"` |
| Score the current model against the labelled tickets | `python -m evals.run_eval` |
| List installed packages and versions | `python -m pip freeze` |

The API also has one protected endpoint, which needs the admin key from your `.env`:

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/admin/reseed `
  -Headers @{ "X-API-Key" = "local-dev-key-not-a-real-secret" }
```

```bash
# macOS/Linux
curl -X POST http://127.0.0.1:8000/api/admin/reseed -H "X-API-Key: local-dev-key-not-a-real-secret"
```

## Using a real model

Everything above ran on the fake provider. To use Claude you need an Anthropic API key
from your team or from the Claude Console, and each ticket then costs a small amount of
real money.

1. Open **your** `.env` (never `.env.example`). Set `LLM_PROVIDER=anthropic`, and put your
   key after the `=` on the `ANTHROPIC_API_KEY` line. `TRIAGE_MODEL` chooses the model; the
   template starts on `claude-opus-5-5`, and step 4 is how you decide whether to keep it.

2. Restart the backend. <http://127.0.0.1:8000/health> now names the model.
3. Try one ticket: `python -m scripts.triage_one "Laptop will not start" "Black screen"`.
4. Compare models on the same 40 tickets:

   ```powershell
   python -m evals.run_eval --models haiku sonnet opus
   ```

   That is 120 real calls. Run on 8 December 2026 it took about three minutes and cost
   $0.29 in total. The table it printed is in `evals/README.md`, and its rows are committed
   as `evals/results/comparison-2026-12-08.csv`, so the notebook can chart real results
   without a key.

`TRIAGE_MODEL` must be one of the IDs in `config/models.toml`, which is also where the
prices live. Prices change: that file says when its numbers were copied and from where.

**The key is a secret that costs money.** It belongs in `.env` and nowhere else: not in
chat, a ticket, a notebook, a screenshot or a commit. If it gets out, follow
`docs/if-a-key-leaks.md`, starting with step 1.

## The API

| Method and path | What it does | Answers |
|---|---|---|
| `GET /health` | Is the service up, in which environment, with which model? | 200 |
| `GET /api/tickets?status=open` | List tickets; `status` is optional | 200 |
| `POST /api/tickets` | Open a ticket and ask for an AI suggestion | 201, or 422 if the data is invalid |
| `POST /api/tickets/{id}/triage` | Ask (again) for an AI suggestion | 200, 404 if missing, 502 if the model failed |
| `POST /api/tickets/{id}/close` | Close a ticket | 200, 404 if missing, 409 if already closed |
| `GET /api/summary` | Counts of open, closed and overdue tickets | 200 |
| `POST /api/admin/reseed` | Reload the sample tickets | 200, or 401 without the key |

Opening a ticket always works, even when the model does not: the ticket is saved first,
and a failed suggestion is logged and left empty.

## When something goes wrong

| You see | It means | Fix |
|---|---|---|
| `RuntimeError: ADMIN_API_KEY is not set` | There is no `.env` file yet | Step 2 |
| `ModuleNotFoundError: No module named 'uvicorn'` (or another package from `requirements.txt`) | The environment is not active, or the packages are not installed | Step 1; look for the prompt prefix |
| `ModuleNotFoundError: No module named 'backend'` | You ran a file directly, or from the wrong folder | Run from the repo root with `python -m …` |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | PowerShell's default policy on Windows | `Set-ExecutionPolicy -Scope Process RemoteSigned`, then activate again |
| The page says "Cannot reach the API" | The backend is not running, or the page's address is not in `FRONTEND_ORIGINS` | Step 3; check `.env` |
| `[Errno 10048] error while attempting to bind` (macOS/Linux: `address already in use`) | Something else has port 8000 | Change `APP_PORT` in `.env` **and** `frontend/config.js` |
| `sqlite3.OperationalError: table tickets has no column named description` | Your `data/helpdesk.db` is from an older version of this repo | Delete `data/helpdesk.db` and start the backend again |

And when the model is the problem. With the real provider these come from Anthropic;
with the fake one, type the phrase in the last column into a ticket's description to see
the same failure for free.

| You see | It means | Fix | Fake it |
|---|---|---|---|
| `RuntimeError: LLM_PROVIDER=anthropic but ANTHROPIC_API_KEY is not set` | The real provider is selected and there is no key | Put the key in `.env`, or set `LLM_PROVIDER=fake` | |
| `Anthropic rejected the API key (HTTP 401)` | The key is mistyped, revoked or from another account | Check `ANTHROPIC_API_KEY` in `.env`; make a new key if it was revoked | |
| `The model did not answer within 20 seconds` | The provider was slow, or your network was | Try again; raise `timeout_seconds` in `config/models.toml` | `[fake:timeout]` |
| `The model provider is rate-limiting us (HTTP 429)` | Too many requests, or the account is out of credit | Wait a minute; check the Console's usage page | `[fake:rate-limit]` |
| `The model's reply was not valid JSON` | The model answered with something we cannot use | Click **Suggest** to ask again; if it keeps happening, look at the prompt | `[fake:nonsense]` |
| `No price for model '…'` | `TRIAGE_MODEL` is not in `config/models.toml` | Use one of the IDs listed there | |

In the page these appear as a red banner when you click **Suggest**. When you *open* a
ticket they appear only in the backend's log, as a `WARNING`, and the ticket is saved
without a suggestion.

One trap on Windows: with `APP_ENV=dev` (the default), a second copy of this app started
on the same port gives **no** error. Both run, and either one may answer. If a change you
made seems to have no effect, look for a forgotten terminal still running `python -m backend`.
