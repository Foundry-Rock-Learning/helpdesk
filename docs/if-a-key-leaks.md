# If an API key leaks

A key has leaked if it has been anywhere other people or other systems can read it:
a commit (even one you deleted afterwards), a chat message, a ticket, a screenshot,
a notebook output, a log file, a screen share or a recording.

Deleting the message or the commit does not undo it. Copies exist. Treat the key as
public from that moment, and do these in order.

## 1. Revoke the key, now

Claude Console → **API keys** → find the key → **Delete**. This takes seconds and is
the only step that stops the damage. Do it before you tell anyone, before you clean
anything up, and even if you are not sure anyone saw it. A revoked key costs you five
minutes; a stolen one costs whatever someone spends with it.

If you cannot reach the Console, ask whoever owns the account to do it. Do not wait.

## 2. Make a new key and put it in `.env`

Create a new key in the Console, put it in your own `.env` after `ANTHROPIC_API_KEY=`,
and restart the app. Anywhere else the old key was used (a teammate's `.env`, a
deployment's secret store) needs the new one too.

## 3. Tell your team

Say what leaked, where, and when you revoked it. Nobody reasonable is angry about a
leak that was revoked in ten minutes. Leaks that stay quiet are the expensive ones.

## 4. Check what it was used for

Console → **Usage**. Look for calls you did not make between the leak and the revoke.
Report anything you find to whoever pays the bill.

## 5. Clean up, last

Remove the key from wherever it appeared: edit the message, clear the notebook output,
delete the log. If it was committed, ask a senior colleague before rewriting git
history; with the key already revoked, there is no hurry.

## How this repo tries to stop it happening

| Guard | Where |
|---|---|
| `.env` is never committed | `.gitignore` |
| The template has an empty value, so there is nothing to copy by mistake | `.env.example` |
| Printing or logging the settings does not show secrets | `backend/config.py` (`repr=False`) |
| Error messages name the setting, never its value | `backend/llm.py` |
| Tests and CI run without any key | `tests/conftest.py`, `.github/workflows/ci.yml` |

One guard is missing on purpose, because it belongs to your team and not to this
repo: a spending limit on the key. Set one in the Console. It turns the worst case
from "unlimited" into a number you chose.
