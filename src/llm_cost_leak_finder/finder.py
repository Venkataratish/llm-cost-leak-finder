"""Find simple cost leaks in LLM usage logs.

I kept reading about LLM bills growing for boring reasons. Not one
huge call. The same call sent again. A retry that keeps retrying.
A very long prompt where a short one would do.

This scans a list of usage rows and flags those patterns. Prices
here are sample prices I made up for the demo. They are not any
provider's real prices.
"""

# Sample prices, dollars per 1,000 tokens. Made up on purpose so
# nobody reads this as a real price list.
SAMPLE_PRICES = {
    "large-model": {"input": 0.010, "output": 0.030},
    "small-model": {"input": 0.001, "output": 0.002},
}

# A prompt longer than this is worth a second look.
BIG_PROMPT_TOKENS = 8000

# A tiny job on the large model is worth a second look too.
TINY_JOB_TOKENS = 600


def row_cost(row, prices=SAMPLE_PRICES):
    price = prices.get(row["model"])
    if price is None:
        return 0.0
    return (
        row.get("prompt_tokens", 0) / 1000 * price["input"]
        + row.get("output_tokens", 0) / 1000 * price["output"]
    )


def find_duplicates(rows, prices=SAMPLE_PRICES):
    """Same prompt hash sent again after it already worked."""
    seen = {}
    findings = []
    for row in rows:
        key = (row.get("prompt_hash"), row["model"])
        if not row.get("prompt_hash"):
            continue
        if row.get("status") == "success" and key in seen:
            findings.append({
                "kind": "duplicate_call",
                "feature": row.get("feature", "unknown"),
                "detail": "same prompt as %s sent again" % seen[key],
                "wasted": row_cost(row, prices),
                "fix": "cache the first answer or stop the double send",
            })
        elif row.get("status") == "success":
            seen[key] = row["id"]
    return findings


def find_retry_loops(rows, prices=SAMPLE_PRICES):
    """One request that keeps failing and keeps being sent."""
    by_request = {}
    for row in rows:
        by_request.setdefault(row.get("request_id"), []).append(row)

    findings = []
    for request_id, group in by_request.items():
        if not request_id:
            continue
        failed = [r for r in group if r.get("status") == "error"]
        if len(failed) >= 3:
            # The first try is fair. The rest is the leak.
            wasted = sum(row_cost(r, prices) for r in failed[1:])
            findings.append({
                "kind": "retry_loop",
                "feature": group[0].get("feature", "unknown"),
                "detail": "request %s failed %d times" % (request_id, len(failed)),
                "wasted": wasted,
                "fix": "cap retries and wait longer between tries",
            })
    return findings


def find_big_prompts(rows, prices=SAMPLE_PRICES, limit=BIG_PROMPT_TOKENS):
    findings = []
    for row in rows:
        tokens = row.get("prompt_tokens", 0)
        if tokens <= limit:
            continue
        price = prices.get(row["model"])
        if price is None:
            continue
        extra = tokens - limit
        findings.append({
            "kind": "oversized_prompt",
            "feature": row.get("feature", "unknown"),
            "detail": "%s sent a %d token prompt" % (row["id"], tokens),
            "wasted": extra / 1000 * price["input"],
            "fix": "trim old history or send only the needed part",
        })
    return findings


def find_tiny_jobs_on_big_model(rows, prices=SAMPLE_PRICES):
    """Small job, big model. A smaller model may be enough.

    I only flag it. Whether the small model is good enough is a
    quality call, not a cost call.
    """
    findings = []
    if "small-model" not in prices:
        return findings
    for row in rows:
        total = row.get("prompt_tokens", 0) + row.get("output_tokens", 0)
        if row["model"] != "large-model" or total > TINY_JOB_TOKENS:
            continue
        if row.get("status") != "success":
            continue
        small_row = dict(row, model="small-model")
        saving = row_cost(row, prices) - row_cost(small_row, prices)
        if saving <= 0:
            continue
        findings.append({
            "kind": "big_model_tiny_job",
            "feature": row.get("feature", "unknown"),
            "detail": "%s used the large model for %d tokens" % (row["id"], total),
            "wasted": saving,
            "fix": "test this feature on the small model first",
        })
    return findings


def scan(rows, prices=SAMPLE_PRICES):
    findings = (
        find_duplicates(rows, prices)
        + find_retry_loops(rows, prices)
        + find_big_prompts(rows, prices)
        + find_tiny_jobs_on_big_model(rows, prices)
    )
    findings.sort(key=lambda f: f["wasted"], reverse=True)

    total_spend = sum(row_cost(r, prices) for r in rows)
    # One row can show up in two findings, so this estimate can
    # count the same money twice. I cap it at the total spend and
    # say so in the report instead of hiding it.
    estimated = min(sum(f["wasted"] for f in findings), total_spend)

    return {
        "calls": len(rows),
        "total_spend": round(total_spend, 4),
        "estimated_leak": round(estimated, 4),
        "leak_percent": round(100 * estimated / total_spend, 1) if total_spend else 0.0,
        "findings": [
            dict(f, wasted=round(f["wasted"], 4)) for f in findings
        ],
    }
