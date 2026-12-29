#!/usr/bin/env python3
"""Gate de qualidade: roda a suíte e reprova o que piorou em relação à baseline da v1."""

import json
import sys
from collections import Counter
from pathlib import Path

from run import EVALS, describe, quoted, run_suite, write_report

BASELINE = EVALS / "baselines" / "v1-baseline.json"

NOT_REJECTED = {None: "PASS", "known": "CONHECIDO"}
REJECTIONS = {
    "error": ("avaliador com erro", "avaliadores com erro"),
    "missing": ("item sumiu da suíte", "itens sumiram da suíte"),
    "incident": ("item de incidente falhando", "itens de incidente falhando"),
    "regression": ("regressão", "regressões"),
    "new": ("item novo falhando", "itens novos falhando"),
}


def load_baseline(path):
    items = json.loads(Path(path).read_text(encoding="utf-8"))["items"]
    baseline = {item["id"]: item for item in items}
    if not items or len(baseline) != len(items):
        raise ValueError(f"{path}: sem itens ou com ids repetidos")
    invalid = [item["id"] for item in items if item["status"] not in ("PASS", "FAIL")]
    if invalid:
        raise ValueError(f"{path}: itens sem PASS nem FAIL: {quoted(invalid)}")
    return baseline


def verdict(now, before, incident):
    """O motivo da reprovação (chave de REJECTIONS), "known" para falha conhecida ou None."""
    if now is None:
        return "missing"
    if now == "PASS":
        return None
    if now != "FAIL":
        return "error"
    if incident:
        return "incident"
    return {"PASS": "regression", "FAIL": "known"}.get(before, "new")


def compare(baseline, items):
    """Compara os itens de um relatório com a baseline, por id."""
    current = {item["id"]: item for item in items}
    results = []
    for item_id in {**current, **baseline}:
        now, before = current.get(item_id, {}), baseline.get(item_id, {})
        incident = now.get("incident") or before.get("incident")
        results.append({"id": item_id, "incident": incident,
                        "baseline": before.get("status", "ausente"), "now": now.get("status", "ausente"),
                        "reason": now.get("reason", "o item está na baseline e não foi executado"),
                        "verdict": verdict(now.get("status"), before.get("status"), incident)})
    return results


def rejections(results):
    """A contagem por motivo de reprovação, vazia quando o gate aprova."""
    counts = Counter(r["verdict"] for r in results if r["verdict"] not in NOT_REJECTED)
    return ", ".join(f"{n} {REJECTIONS[key][n > 1]}" for key, n in counts.items())


def show(result):
    label = NOT_REJECTED.get(result["verdict"], "FAIL")
    name = result["id"] + (f" ({result['incident']})" if result["incident"] else "")
    print(f"{label:<9} {name:<50} baseline: {result['baseline']:<7}  agora: {result['now']}")
    if result["verdict"]:
        print(f"          motivo: {result['reason']}")


def main():
    try:
        baseline = load_baseline(BASELINE)
    except Exception as exc:
        print(f"gate: REPROVADO (baseline ausente ou ilegível: {describe(exc)})")
        return 1
    try:
        report = run_suite()
        path = write_report(report)
        results = compare(baseline, report["items"])
        print(f"\ncomparação com {BASELINE.name} (ambiente: {report['environment']})\n")
        for result in results:
            show(result)
        rejected = rejections(results)
    except Exception as exc:
        print(f"gate: REPROVADO (falha do próprio gate: {describe(exc)})")
        return 1
    print(f"\nrelatório: {path}\ngate: " + (f"REPROVADO ({rejected})" if rejected else "APROVADO"))
    return 1 if rejected else 0


if __name__ == "__main__":
    sys.exit(main())
