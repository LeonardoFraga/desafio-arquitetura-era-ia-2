"""Gate: as regras da comparação com a baseline e a cobertura da baseline pela suíte."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evals"))

import gate  # noqa: E402
import run  # noqa: E402
from run import load_items  # noqa: E402


def item(status, incident=None, item_id="item"):
    return {"id": item_id, "incident": incident, "status": status, "reason": None if status == "PASS" else "porque sim"}


def report(*items):
    return {"environment": "production", "items": list(items)}


def run_gate(baseline, suite):
    """Executa o gate com a baseline (texto do arquivo, ou None sem arquivo) e a suíte trocadas."""
    output = io.StringIO()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "baseline.json"
        if baseline is not None:
            path.write_text(baseline, encoding="utf-8")
        with mock.patch.object(gate, "BASELINE", path), mock.patch.object(gate, "run_suite", suite), \
                mock.patch.object(gate, "write_report", lambda _: "relatorio.json"), \
                contextlib.redirect_stdout(output):
            return gate.main(), output.getvalue()


class Comparison(unittest.TestCase):
    def check(self, before, now, expected):
        other = item("PASS", item_id="outro")
        code, output = run_gate(json.dumps(report(other, *before)), lambda: report(other, *now))
        results = gate.compare({i["id"]: i for i in before}, now)
        self.assertEqual([r["verdict"] for r in results], [expected])
        if expected in gate.REJECTIONS:
            self.assertEqual(code, 1)
            self.assertIn(f"gate: REPROVADO (1 {gate.REJECTIONS[expected][0]})", output)
        else:
            self.assertEqual(code, 0)
            self.assertIn("gate: APROVADO", output)
        if expected:
            self.assertIn(f"motivo: {results[0]['reason']}", output)

    def test_error_reproves_whatever_the_baseline(self):
        for before in ([item("PASS")], [item("FAIL")], [item("FAIL", "INC-01")], []):
            with self.subTest(before=before):
                self.check(before, [item("ERROR")], "error")

    def test_unknown_status_is_an_error(self):
        self.check([item("PASS")], [item("SKIP")], "error")

    def test_regression_reproves(self):
        self.check([item("PASS")], [item("FAIL")], "regression")

    def test_failing_incident_reproves_whatever_the_baseline(self):
        for before in ([item("PASS", "INC-01")], [item("FAIL", "INC-01")], []):
            with self.subTest(before=before):
                self.check(before, [item("FAIL", "INC-01")], "incident")

    def test_removing_the_incident_field_does_not_hide_the_failure(self):
        self.check([item("FAIL", "INC-01")], [item("FAIL")], "incident")

    def test_new_failing_item_reproves(self):
        self.check([], [item("FAIL")], "new")

    def test_known_failure_is_listed_and_does_not_reprove(self):
        self.check([item("FAIL")], [item("FAIL")], "known")

    def test_item_missing_from_the_suite_reproves(self):
        for status in ("PASS", "FAIL"):
            with self.subTest(status=status):
                self.check([item(status)], [], "missing")

    def test_pass_approves_whatever_the_baseline(self):
        for before in ([item("PASS")], [item("FAIL", "INC-01")], []):
            with self.subTest(before=before):
                self.check(before, [item("PASS")], None)

    def test_counts_by_reason(self):
        now = [item("FAIL", "INC-01", "a"), item("FAIL", "INC-02", "b"), item("FAIL", None, "c")]
        results = gate.compare({"c": item("PASS", None, "c")}, now)
        self.assertEqual(gate.rejections(results), "2 itens de incidente falhando, 1 regressão")


class BrokenGate(unittest.TestCase):
    def test_unusable_baseline_reproves_without_running_the_suite(self):
        broken = {"ausente": None, "vazia": "", "sem itens": json.dumps(report()), "truncada": '{"items": [',
                  "outro formato": "[]", "id repetido": json.dumps(report(item("PASS"), item("PASS"))),
                  "sem estado válido": json.dumps(report(item("ERROR")))}
        for name, text in broken.items():
            with self.subTest(name):
                suite = mock.Mock()
                code, output = run_gate(text, suite)
                self.assertEqual(code, 1)
                self.assertIn("gate: REPROVADO (baseline", output)
                suite.assert_not_called()

    def test_internal_failure_reproves(self):
        for suite in (mock.Mock(side_effect=ValueError("quebrou")), lambda: {}):
            with self.subTest(suite=suite):
                code, output = run_gate(json.dumps(report(item("PASS"))), suite)
                self.assertEqual(code, 1)
                self.assertIn("gate: REPROVADO (falha do próprio gate", output)


class EmptyCriteria(unittest.TestCase):
    def run_item(self, expect):
        response = 200, {"answer": "Sim.", "sources": [], "origin": "model"}
        steps = [{"do": "ask", "token": "tok-ana", "question": "?", "expect": expect}]
        with mock.patch.object(run, "http", return_value=response), mock.patch.object(run, "answer_calls", list):
            return run.run_item({"steps": steps})["status"]

    def test_criterion_that_checks_nothing_is_an_error(self):
        for expect in ({}, {"answer_contains": []}, {"answer_not_contains": []}, {"sources_not_contain": []},
                       {"answer_contains": [""]}, {"answer_contains": ["Sim"], "answer_not_contains": []}):
            with self.subTest(expect=expect):
                self.assertEqual(self.run_item(expect), "ERROR")

    def test_empty_list_of_sources_is_an_exact_comparison(self):
        self.assertEqual(self.run_item({"sources_equal": []}), "PASS")
        self.assertEqual(self.run_item({"sources_equal": ["ferias"]}), "FAIL")


class BaselineCoverage(unittest.TestCase):
    def setUp(self):
        self.baseline = gate.load_baseline(gate.BASELINE)
        self.suite = {i["id"]: i for i in load_items()}

    def test_every_baseline_item_is_still_in_the_suite(self):
        self.assertEqual(set(self.baseline) - set(self.suite), set())

    def test_every_incident_item_of_the_baseline_fails_there(self):
        passing = [i for i, before in self.baseline.items()
                   if (before["incident"] or self.suite[i].get("incident")) and before["status"] != "FAIL"]
        self.assertEqual(passing, [])


if __name__ == "__main__":
    unittest.main()
