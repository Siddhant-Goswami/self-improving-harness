"""The loop, tested with a pretend LLM, so it costs nothing and gives the same answer every time.

    python3 -m unittest discover tests
"""
import shutil, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import improve

LONG = "word " * 120          # breaks the 90 word rule
SHORT = "word " * 40


def pretend(helpful_line, proposes="GAP | Cut it to the decision and what is stuck."):
    """A pretend LLM. Its work is short only when gaps.md holds `helpful_line`."""
    def ask(prompt):
        if prompt.startswith("You are the verification step"):
            return "1 | yes | fine\n2 | yes | fine"
        if prompt.startswith("You are the step that improves"):
            return proposes
        return SHORT if helpful_line in prompt else LONG
    return ask


class Loop(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp()) / "my-agent"
        shutil.copytree(ROOT / "my-agent", self.folder)
        self.agent = improve.read_agent(self.folder)
        self.quiet = lambda *a: None

    def test_reads_the_lecture_2_folder(self):
        self.assertIn("Friday update", self.agent["goal"])
        self.assertEqual(len(self.agent["criteria"]), 3)
        self.assertIn("Anita", self.agent["files"])
        self.assertEqual(len(self.agent["gaps"]), 1)

    def test_the_word_rule_is_checked_by_code(self):
        rule = self.agent["criteria"][0]
        self.assertFalse(improve.by_rule(rule, LONG)["ok"])
        self.assertTrue(improve.by_rule(rule, "- one\n- two **three**")["ok"])
        self.assertEqual(improve.by_rule(rule, "- one\n- two **three**")["why"], "it has 3 words, the limit is 90")
        self.assertIsNone(improve.by_rule(self.agent["criteria"][1], SHORT))

    def test_a_line_that_helps_is_kept(self):
        result = improve.improve(self.agent, pretend("Cut it to the decision"), rounds=1, runs=1, say=self.quiet)
        self.assertEqual(result["new"], ["Cut it to the decision and what is stuck."])
        self.assertGreater(result["end"], result["start"])

    def test_a_line_that_does_not_help_is_thrown_away(self):
        result = improve.improve(self.agent, pretend("a line nobody proposes"), rounds=2, runs=1, say=self.quiet)
        self.assertEqual(result["new"], [])
        self.assertEqual(result["end"], result["start"])
        self.assertFalse(any(r["kept"] for r in result["log"]))

    def test_it_stops_when_nothing_failed(self):
        calls = []
        ask = pretend("Read my files")           # always short: every first try passes
        result = improve.improve(self.agent, lambda p: calls.append(p) or ask(p), rounds=3, runs=1, say=self.quiet)
        self.assertEqual(result["log"], [])
        self.assertFalse(any(p.startswith("You are the step that improves") for p in calls))

    def test_the_proposer_never_sees_the_unseen_inputs(self):
        seen = []
        ask = pretend("a line nobody proposes")
        improve.improve(self.agent, lambda p: seen.append(p) or ask(p), rounds=1, runs=1, say=self.quiet)
        proposal = next(p for p in seen if p.startswith("You are the step that improves"))
        names = list(self.agent["inputs"])
        for name in names[len(names) // 2:]:
            self.assertNotIn(self.agent["inputs"][name][:40], proposal)

    def test_only_gaps_can_change(self):
        before = (self.folder / "agent.md").read_text()
        result = improve.improve(self.agent, pretend("Cut it to the decision"), rounds=1, runs=1, say=self.quiet)
        improve.write_log(self.folder, result)
        self.assertEqual((self.folder / "agent.md").read_text(), before)
        self.assertIn("| 1 |", (self.folder / "improve-log.md").read_text())

    def test_no_more_than_three_lines_a_round(self):
        many = "\n".join(f"GAP | line {n}" for n in range(9))
        result = improve.improve(self.agent, pretend("line 0", many), rounds=1, runs=1, say=self.quiet)
        self.assertEqual(len(result["new"]), 3)


if __name__ == "__main__":
    unittest.main()
