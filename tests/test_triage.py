"""失败分诊：分支优先级必须 impervious 于错误的「加机器」直觉。"""
import unittest

from gbtk.record import Record
from gbtk.triage import DEFAULT_STAGE2_BUDGET_S, Measurement, triage

BASE = dict(
    commit="845e3c1d2a4b5c6d7e8f90a1b2c3d4e5f6071829",
    toolchain="lean 4.36.0",
    command="lake env lean Test.lean",
    exit="137 (SIGKILL)",
    peak_rss_mb="12526",
    termination="local_cap",
)


def rec(**over):
    return Record(**{**BASE, **over})


class TriageTest(unittest.TestCase):
    def test_stack_wins_over_every_resource_rule(self):
        """爆栈与段数无关：即使总耗时和总内存都超，也必须先判栈。"""
        verdict = triage(
            rec(exit="0xC0000409"),
            Measurement(stage="stage2", segments=1489, seconds_per_segment=707,
                        rss_per_segment_mb=3988, diagnostic_lines=0),
        )
        self.assertEqual(verdict["action"], "HALVE_SEGMENT")

    def test_segv_with_recursion_text_also_counts_as_stack(self):
        verdict = triage(
            rec(exit="1"),
            Measurement(stage="stage2", segments=22, diagnostic_lines=0,
                        stderr_tail="maximum recursion depth exceeded"),
        )
        self.assertEqual(verdict["action"], "HALVE_SEGMENT")

    def test_single_segment_over_budget_stops_the_plan(self):
        verdict = triage(
            rec(),
            Measurement(stage="stage2", segments=1489,
                        seconds_per_segment=DEFAULT_STAGE2_BUDGET_S + 257),
        )
        self.assertEqual(verdict["action"], "STOP_SAME_PLAN")

    def test_total_time_over_budget_splits_segments(self):
        verdict = triage(
            rec(),
            Measurement(stage="stage2", segments=1489, seconds_per_segment=707),
        )
        self.assertEqual(verdict["action"], "SPLIT_SEGMENTS")

    def test_memory_projection_reduces_batch(self):
        verdict = triage(
            rec(exit="137"),
            Measurement(stage="local", segments=10, seconds_per_segment=30,
                        rss_per_segment_mb=3988, diagnostic_lines=0),
        )
        self.assertEqual(verdict["action"], "REDUCE_BATCH")
        self.assertIn("38.9 GiB", verdict["reason"])

    def test_empty_diagnostics_without_source_asks_for_one_measurement(self):
        verdict = triage(
            rec(exit="state: error", peak_rss_mb="-", termination="unknown"),
            Measurement(stage="unknown", diagnostic_lines=0),
        )
        self.assertEqual(verdict["action"], "MEASURE_ONE")

    def test_real_diagnostics_mean_the_proof_is_wrong(self):
        verdict = triage(
            rec(exit="1", termination="judge"),
            Measurement(stage="judge", diagnostic_lines=3),
        )
        self.assertEqual(verdict["action"], "FIX_PROOF")

    def test_clean_exit_is_not_a_failure_sample(self):
        verdict = triage(rec(exit="0", termination="normal"), Measurement())
        self.assertEqual(verdict["action"], "REPORT")

    def test_every_verdict_carries_evidence_and_one_next_step(self):
        for verdict in (
            triage(rec(exit="0xC0000409"), Measurement()),
            triage(rec(), Measurement(stage="stage2", segments=9, seconds_per_segment=900)),
        ):
            self.assertTrue(verdict["evidence"])
            self.assertTrue(verdict["next"])
            self.assertEqual(set(verdict), {"action", "reason", "evidence", "next"})


if __name__ == "__main__":
    unittest.main()
