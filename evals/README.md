# Evals: is the triage any good?

`tickets.jsonl` holds 40 sample tickets. A person wrote the "right" priority and
category for each one, using the rules in `prompts/triage.md`. `run_eval.py` sends
every ticket through the same code the app uses and counts how often the model agrees.

```powershell
python -m evals.run_eval                              # the fake provider: free, offline
python -m evals.run_eval --models haiku sonnet opus   # three real models: needs a key, costs money
python -m evals.run_eval --models haiku --limit 5     # a cheap first try
```

Each run prints a table and writes one row per ticket per model to
`results/results.csv`, which `notebooks/eval_results.ipynb` reads.

## One real run

Three Claude models over the same 40 tickets, run once on 8 December 2026 with the
prompt and settings in this repo (prompt version `785846d2`, `effort = "low"`). Nothing
was adjusted afterwards. The rows are in `results/comparison-2026-12-08.csv`.

```text
model                tickets  priority  category   both  clear ambig.   $/ticket  s/ticket errors
claude-haiku-5-5          40       90%       88%    82%    96%    50%   0.000119      1.23      0
claude-sonnet-5-5         40      100%       90%    90%   100%    67%   0.002399      1.91      0
claude-opus-5-5           40       98%       92%    90%   100%    67%   0.004723      1.61      0

Total cost of this run: $0.2896
```

For comparison, the fake provider's keyword rules score 45% on `both`, at no cost.

What the run does and does not show:

- Sonnet and Opus got every clear ticket right and missed the same number overall (4 of
  40). Haiku missed 7, one of them a clear ticket (34: it called a failing battery low).
- All three missed tickets 27, 32 and 33, and all three chose the alternative that the
  ticket's own note describes. That is evidence about the labels as much as the models.
- Opus cost 40 times as much per ticket as Haiku and twice as much as Sonnet. At 10,000
  tickets that is about $47, $24 and $1.20.
- It is one run. Run it again and a ticket or two may move.

## Read this before trusting a number

- **The labels are one person's opinion.** 12 of the 40 tickets are marked
  `"ambiguous": true`, with a note saying what else a reasonable person might have
  chosen. The table reports clear and ambiguous tickets separately for that reason.
- **40 tickets is small.** One ticket is 2.5 points of accuracy. A model that scores
  36 and one that scores 34 have not been shown to differ.
- **The tickets are written, not collected.** Real tickets are messier. This set
  shows how an eval works; it does not show how a model does on your tickets.
- **Do not edit the labels to make a model look better.** If a label is wrong, fix it
  for a stated reason, and re-run every model.
- **Seconds per ticket is one call at a time from one laptop.** It includes the network.
