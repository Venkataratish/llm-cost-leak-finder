# LLM Cost Leak Finder

I kept reading about LLM bills growing for boring reasons. Not one
huge call. The same call sent again. A retry that keeps retrying.
A very long prompt where a short one would do. A tiny job sent to
the biggest model.

So I built a small scanner for that. It reads a usage log and
flags four patterns, with a plain estimate of what each one costs.

> **Current status:** Version 1 is plain Python, no dependencies.
> The usage log in `data/` is fictional, and the model prices are
> sample prices I made up. This is not real provider data, and
> the saving is an estimate, not a promise.

## Live demo

Try it in the browser:
https://venkataratish.github.io/projects/llm-cost-leak-finder/

It scans the same fictional sample log. The big one is a chat
feature sending a 24,000 token prompt. That single habit is most
of the leak.

## What it flags

- **Duplicate calls.** Same prompt hash sent again after it
  already worked. Cache the first answer.
- **Retry loops.** One request failing 3 or more times. The
  first try is fair. The rest is the leak.
- **Oversized prompts.** Prompts over 8,000 tokens. Only the
  tokens over the limit count as waste.
- **Tiny jobs on the big model.** Under 600 tokens total on the
  large model. I only flag it. Whether the small model is good
  enough is a quality call.

On the fictional sample: 12 calls, $0.42 sample spend, about
$0.21 estimated leak. Those numbers describe my sample log only.

The hard part was not double counting. One row can be a
duplicate and a tiny job at the same time, so the estimate is
capped at the total spend instead of quietly counting the same
money twice.

## Run it

Python 3.11 or newer. No third-party dependencies.

```bash
PYTHONPATH=src python -m llm_cost_leak_finder
```

## Run tests

```bash
python -m unittest discover -s tests -v
```

16 tests cover each pattern, the clean cases that should not be
flagged, and the estimate never going over total spend. CI runs
the same suite on every push.

## What does not work yet

- Sample prices only. Real pricing has cached tokens, batch
  discounts, and tiers I do not model.
- A duplicate may be on purpose. Two users can ask the same
  thing, and fresh answers may be the point.
- It reads a log file. It does not connect to any provider, and
  it does not fix anything by itself.
- Thresholds are my judgement, not measured numbers.

Next step for me: read a real log format and see which fields
are actually there.

## Project structure

```text
src/llm_cost_leak_finder/finder.py   the four checks and the report
src/llm_cost_leak_finder/cli.py      run it on the sample log
data/sample_usage.json               fictional log, sample prices
tests/test_finder.py                 16 tests
demo/index.html                      browser demo, same checks
```
