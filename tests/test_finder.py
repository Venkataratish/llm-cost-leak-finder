import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from llm_cost_leak_finder.finder import (
    find_big_prompts,
    find_duplicates,
    find_retry_loops,
    find_tiny_jobs_on_big_model,
    row_cost,
    scan,
)


def row(**kw):
    base = {
        "id": "call-1",
        "request_id": "req-1",
        "feature": "test feature",
        "model": "large-model",
        "prompt_hash": "hash-1",
        "prompt_tokens": 1000,
        "output_tokens": 100,
        "status": "success",
    }
    base.update(kw)
    return base


class CostTests(unittest.TestCase):
    def test_row_cost_uses_sample_prices(self):
        # 1000 input at 0.010 + 100 output at 0.030 per 1k
        self.assertAlmostEqual(row_cost(row()), 0.013)

    def test_unknown_model_costs_zero_not_crash(self):
        self.assertEqual(row_cost(row(model="mystery-model")), 0.0)


class DuplicateTests(unittest.TestCase):
    def test_second_same_prompt_is_a_leak(self):
        rows = [row(id="a"), row(id="b")]
        findings = find_duplicates(rows)
        self.assertEqual(len(findings), 1)
        self.assertIn("a", findings[0]["detail"])

    def test_different_prompts_are_fine(self):
        rows = [row(id="a", prompt_hash="h1"), row(id="b", prompt_hash="h2")]
        self.assertEqual(find_duplicates(rows), [])

    def test_failed_first_try_is_not_a_duplicate(self):
        rows = [row(id="a", status="error"), row(id="b")]
        self.assertEqual(find_duplicates(rows), [])


class RetryTests(unittest.TestCase):
    def test_three_failures_is_a_loop(self):
        rows = [row(id=str(i), status="error") for i in range(3)]
        findings = find_retry_loops(rows)
        self.assertEqual(len(findings), 1)

    def test_two_failures_is_not_flagged(self):
        rows = [row(id=str(i), status="error") for i in range(2)]
        self.assertEqual(find_retry_loops(rows), [])

    def test_first_try_is_not_counted_as_waste(self):
        rows = [row(id=str(i), status="error") for i in range(3)]
        wasted = find_retry_loops(rows)[0]["wasted"]
        self.assertAlmostEqual(wasted, 2 * row_cost(rows[0]))


class BigPromptTests(unittest.TestCase):
    def test_oversized_prompt_flagged_with_extra_only(self):
        findings = find_big_prompts([row(prompt_tokens=18000)])
        self.assertEqual(len(findings), 1)
        # only the 10k tokens over the limit count
        self.assertAlmostEqual(findings[0]["wasted"], 0.10)

    def test_normal_prompt_not_flagged(self):
        self.assertEqual(find_big_prompts([row(prompt_tokens=4000)]), [])


class TinyJobTests(unittest.TestCase):
    def test_tiny_job_on_large_model_flagged(self):
        findings = find_tiny_jobs_on_big_model(
            [row(prompt_tokens=180, output_tokens=20)]
        )
        self.assertEqual(len(findings), 1)
        self.assertGreater(findings[0]["wasted"], 0)

    def test_big_job_on_large_model_not_flagged(self):
        rows = [row(prompt_tokens=4000, output_tokens=1500)]
        self.assertEqual(find_tiny_jobs_on_big_model(rows), [])

    def test_tiny_job_on_small_model_not_flagged(self):
        rows = [row(model="small-model", prompt_tokens=180, output_tokens=20)]
        self.assertEqual(find_tiny_jobs_on_big_model(rows), [])


class ScanTests(unittest.TestCase):
    def test_sample_log_finds_all_four_kinds(self):
        path = os.path.join(os.path.dirname(__file__), "..", "data", "sample_usage.json")
        with open(path) as f:
            rows = json.load(f)["rows"]
        report = scan(rows)
        kinds = {f["kind"] for f in report["findings"]}
        self.assertEqual(
            kinds,
            {"duplicate_call", "retry_loop", "oversized_prompt", "big_model_tiny_job"},
        )

    def test_leak_never_exceeds_total_spend(self):
        rows = [row(id="a"), row(id="b"), row(id="c")]
        report = scan(rows)
        self.assertLessEqual(report["estimated_leak"], report["total_spend"])

    def test_empty_log_is_safe(self):
        report = scan([])
        self.assertEqual(report["calls"], 0)
        self.assertEqual(report["leak_percent"], 0.0)


if __name__ == "__main__":
    unittest.main()
