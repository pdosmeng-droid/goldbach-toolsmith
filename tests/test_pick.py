"""领题筛：分类优先级与「分值=等待时长」的恒等式。"""
import unittest

from gbtk.pick import age_hours_from_points, classify, summarize


def task(tid, points=601, track="representations"):
    return {"id": tid, "points": points, "track": track, "active_claims": 0}


class AgeTest(unittest.TestCase):
    def test_points_are_waiting_time_not_difficulty(self):
        # 601 分 = 600 个 3 分钟 = 30 小时
        self.assertAlmostEqual(age_hours_from_points(601), 30.0)
        # 2591 分 = 2590*3 分钟 = 129.5 小时
        self.assertAlmostEqual(age_hours_from_points(2591), 129.5)

    def test_degenerate_points_do_not_go_negative(self):
        self.assertEqual(age_hours_from_points(0), 0.0)
        self.assertEqual(age_hours_from_points(1), 0.0)


class ClassifyTest(unittest.TestCase):
    def setUp(self):
        self.tasks = [
            task("lease"),
            task("unpublished"),
            task("done"),
            task("cut", track="exceptions"),
            task("open"),
        ]
        self.gaps = [
            {"id": "lease", "proved": False, "generated": False},
            {"id": "unpublished", "proved": True, "generated": False},
            {"id": "done", "proved": True, "generated": True},
            {"id": "cut", "proved": False, "generated": False},
            {"id": "open", "proved": False, "generated": False},
        ]
        self.assignments = {"lease": {"state": "working"}}

    def test_each_row_lands_in_exactly_one_class(self):
        result = {d.task_id: d.cls for d in classify(self.tasks, self.gaps, self.assignments)}
        self.assertEqual(
            result,
            {
                "lease": "LEASED",
                "unpublished": "PROVED_UNPUBLISHED",
                "done": "PROVED",
                "cut": "CUT_REMNANT",
                "open": "OPEN",
            },
        )

    def test_lease_beats_every_other_signal(self):
        """一题既被租走又已证，仍然记 LEASED——抢租约是更贵的错误。"""
        gaps = [{"id": "lease", "proved": True, "generated": True}]
        d = classify([task("lease")], gaps, {"lease": {}})[0]
        self.assertEqual(d.cls, "LEASED")

    def test_missing_gap_row_is_treated_as_open_not_crash(self):
        d = classify([task("ghost")], [], {})[0]
        self.assertEqual(d.cls, "OPEN")

    def test_summary_counts_cover_every_row(self):
        counts = summarize(classify(self.tasks, self.gaps, self.assignments))
        self.assertEqual(counts["TOTAL"], len(self.tasks))
        self.assertEqual(
            counts["LEASED"] + counts["PROVED_UNPUBLISHED"] + counts["PROVED"]
            + counts["CUT_REMNANT"] + counts["OPEN"],
            counts["TOTAL"],
        )


if __name__ == "__main__":
    unittest.main()
