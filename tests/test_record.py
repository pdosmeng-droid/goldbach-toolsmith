"""六行记录的解析与校验。"""
import unittest

from gbtk.record import FIELDS, Record, parse_stderr_signal

GOOD = """commit: 845e3c1d2a4b5c6d7e8f90a1b2c3d4e5f6071829
toolchain: lean 4.36.0 / mathlib fc4f59e
command: cd lean && lake env lean Test845ePrefix.lean
exit: 137 (SIGKILL)
peak_rss_mb: 12526
termination: local_cap"""


class RecordTest(unittest.TestCase):
    def test_roundtrip_keeps_all_six_fields(self):
        rec = Record.from_text(GOOD)
        self.assertEqual(rec.validate(), [])
        self.assertEqual(rec.render(), GOOD)

    def test_parse_ignores_noise_and_is_case_insensitive(self):
        noisy = "这是一段解释\n" + GOOD.replace("commit:", "Commit:") + "\n补充说明：跑了一夜"
        rec = Record.from_text(noisy)
        self.assertEqual(rec.commit, "845e3c1d2a4b5c6d7e8f90a1b2c3d4e5f6071829")
        self.assertEqual(rec.validate(), [])

    def test_missing_field_is_reported_not_silently_defaulted(self):
        rec = Record.from_text(GOOD.replace("peak_rss_mb: 12526\n", ""))
        problems = rec.validate()
        self.assertTrue(any(p.startswith("peak_rss_mb") for p in problems))

    def test_unknown_termination_is_rejected(self):
        rec = Record.from_text(GOOD.replace("termination: local_cap", "termination: oom"))
        self.assertTrue(any("termination" in p for p in rec.validate()))

    def test_rss_must_be_a_bare_number(self):
        rec = Record.from_text(GOOD.replace("peak_rss_mb: 12526", "peak_rss_mb: 12.5 GB"))
        self.assertTrue(any("peak_rss_mb" in p for p in rec.validate()))

    def test_render_order_is_the_protocol(self):
        rec = Record.from_text(GOOD)
        keys = [line.split(":", 1)[0] for line in rec.render().splitlines()]
        self.assertEqual(tuple(keys), FIELDS)


class SignalTest(unittest.TestCase):
    def test_shell_exit_codes_map_to_signals(self):
        self.assertEqual(parse_stderr_signal("137"), "SIGKILL")
        self.assertEqual(parse_stderr_signal("139"), "SIGSEGV")

    def test_explicit_signal_name_wins(self):
        self.assertEqual(parse_stderr_signal("137 (SIGKILL)"), "SIGKILL")

    def test_windows_status_code_is_preserved(self):
        self.assertEqual(parse_stderr_signal("0xC0000409"), "0XC0000409")

    def test_unparseable_exit_returns_empty(self):
        self.assertEqual(parse_stderr_signal("state: error"), "")


if __name__ == "__main__":
    unittest.main()
