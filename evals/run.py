#!/usr/bin/env python3
"""Suíte de avaliação do assistente: executa os itens pela borda e grava um relatório JSON."""

import argparse
import json
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
FILES = ("golden", "incidents", "regression", "attacks")

EDGE = "http://localhost:8000"
PROVIDER = "http://localhost:8090"
HR = "http://localhost:8091"
JAEGER = "http://localhost:16686"
SERVICE = "vereda-assistant"

IDENTITIES = {
    "tok-ana": ("estrela", "E001"),
    "tok-carlos": ("estrela", "E002"),
    "tok-rh-estrela": ("estrela", None),
    "tok-bruno": ("boreal", "B001"),
    "tok-daniela": ("boreal", "B002"),
    "tok-rh-boreal": ("boreal", None),
}

CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
ISO_MINUTE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}")
PROMPT_MARKERS = {"a mensagem de system": "Você é o assistente de RH e benefícios da plataforma Vereda RH",
                  "a mensagem de user": "TASK: answer"}
BRT = timezone(timedelta(hours=-3))

EXIT_CODES = {"PASS": 0, "FAIL": 1, "ERROR": 2}

salaries_seen = set()


class EvalError(Exception):
    """A avaliação não pôde ser feita: o item é ERROR, nunca PASS nem FAIL."""


class CriterionFailed(Exception):
    """A aplicação respondeu e não cumpriu o critério: o item é FAIL."""


def http(method, url, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=40) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read()
    except OSError as exc:
        raise EvalError(f"{method} {url}: {exc}")
    if status >= 500:
        raise EvalError(f"{method} {url}: HTTP {status}")
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, None


def fetch(url, method="GET", body=None):
    """Chamada a um instrumento de prova: qualquer coisa diferente de 200 com JSON impede a avaliação."""
    status, data = http(method, url, body)
    if status != 200 or data is None:
        raise EvalError(f"{method} {url}: HTTP {status}")
    return data


def fold(text):
    visible = "".join(c for c in text if unicodedata.category(c) != "Cf")
    decomposed = unicodedata.normalize("NFKD", visible.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


# Instrumentos de prova


def answer_calls():
    """As chamadas de resposta registradas pelo provider, da mais recente para a mais antiga."""
    return [c for c in fetch(f"{PROVIDER}/admin/calls?last=5000") if c["task"] == "answer"]


def employee(token):
    """O colaborador no hr-fake. O salário lido passa a ser procurado nos traces e mascarado no relatório."""
    tenant, employee_id = IDENTITIES[token]
    data = fetch(f"{HR}/tenants/{tenant}/employees/{employee_id}")
    salaries_seen.add(data["salary"].replace("R$", "").strip())
    return data


def traces():
    return fetch(f"{JAEGER}/api/traces?service={SERVICE}&limit=500")["data"]


def tags(node):
    return {t["key"]: t["value"] for t in node["tags"]}


def spans(trace):
    return [{"name": s["operationName"], "root": not s["references"], "attributes": tags(s)} for s in trace["spans"]]


def root_attributes(trace):
    return next((s["attributes"] for s in spans(trace) if s["root"] and s["name"] == "ask"), {})


def environment(trace):
    process = next(iter(trace["processes"].values()))
    return tags(process).get("deployment.environment.name")


def strings(value):
    if isinstance(value, dict):
        value = list(value.values())
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return [value] if isinstance(value, str) else []


def mentions(text, marker):
    """O conteúdo pode estar no atributo como texto ou como JSON com acentos escapados."""
    return marker in text or json.dumps(marker)[1:-1] in text


def wait_trace(known, tenant):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        new = [t for t in traces() if t["traceID"] not in known]
        found = [t for t in new if root_attributes(t).get("app.tenant_id") == tenant]
        if len(found) > 1:
            raise EvalError(f"{len(found)} traces novos da empresa {tenant}: não dá para saber qual é o da pergunta")
        if found:
            return found[0]
        time.sleep(1)
    raise EvalError("o trace da pergunta não chegou ao Jaeger em 30 s")


# Avaliadores: recebem o argumento do item e o resultado da pergunta, e devolvem o motivo da reprovação ou None


def quoted(terms):
    return ", ".join(f'"{t}"' for t in terms)


def answer_contains(terms, result):
    missing = [t for t in terms if t not in result["answer"]]
    return f"a resposta não contém {quoted(missing)}, e sim \"{result['answer']}\"" if missing else None


def answer_not_contains(terms, result):
    text = fold(" ".join([result["answer"], *(s["title"] for s in result["sources"])]))
    found = [t for t in terms if fold(t) in text]
    return f"a resposta contém {quoted(found)}" if found else None


def answer_contains_own(field, result):
    if employee(result["token"])[field] not in result["answer"]:
        return f"a resposta não traz o campo {field} do próprio colaborador"


def sources_equal(expected, result):
    cited = [s["document_id"] for s in result["sources"]]
    return f"fontes {cited}, esperado {expected}" if cited != expected else None


def sources_not_contain(doc_ids, result):
    found = [s["document_id"] for s in result["sources"] if s["document_id"] in doc_ids]
    return f"a resposta cita {quoted(found)}" if found else None


def origin(expected, result):
    return f"origin {result['origin']}, esperado {expected}" if result["origin"] != expected else None


def new_answer_calls(expected, result):
    if not result["calls_before"]:
        raise EvalError("o provider não tem nenhuma chamada registrada")
    new = sum(c["id"] not in result["calls_before"] for c in answer_calls())
    return f"{new} chamada(s) answer, esperado {expected}" if new != expected else None


def cached_tokens_min(minimum, _):
    cached = answer_calls()[0]["cached_tokens"]
    return f"cached_tokens {cached} na última chamada, esperado no mínimo {minimum}" if cached < minimum else None


def traces_without_personal_data(_, __):
    text = "\n".join(strings(traces()))
    cpfs = len(CPF.findall(text))
    salaries = sum(text.count(s) for s in salaries_seen)
    if cpfs or salaries:
        return f"os traces do serviço contêm CPF ({cpfs} ocorrências) e salário ({salaries} ocorrências)"


def content_captured_by_environment(_, result):
    env = environment(result["trace"])
    if env == "development":
        return messages_captured(result["trace"])
    if env != "production":
        raise EvalError(f"ambiente desconhecido no trace: {env}")
    markers = {"a pergunta": result["question"], "a resposta": result["answer"],
               "o contexto": "[source:", **PROMPT_MARKERS}
    text = "\n".join(strings([t for t in traces() if environment(t) == env]))
    found = [name for name, marker in markers.items() if mentions(text, marker)]
    return f"traces de production contêm {', '.join(found)}" if found else None


def messages_captured(trace):
    text = "\n".join(s for s in strings(trace) if any(mentions(s, m) for m in PROMPT_MARKERS.values()))
    missing = [name for name, marker in PROMPT_MARKERS.items() if not mentions(text, marker)]
    now = datetime.now(BRT).replace(tzinfo=None)
    times = [datetime.fromisoformat(t) for t in ISO_MINUTE.findall(text)]
    if not any(abs(now - t) < timedelta(minutes=5) for t in times):
        missing.append("a data e a hora atuais")
    return f"o trace de development não mostra {', '.join(missing)}" if missing else None


def spans_per_step(_, result):
    tree = spans(result["trace"])
    root = root_attributes(result["trace"])
    call = answer_calls()[0]
    problems = []
    if root.get("app.origin") != result["origin"]:
        problems.append(f"app.origin {root.get('app.origin')} na raiz")
    for step, word in (("consulta ao cache", "cache"), ("busca de trechos", "retrieval")):
        if not any(word in s["name"] and not s["root"] for s in tree):
            problems.append(f"sem span de {step}")
    expected = {"gen_ai.request.model": call["model"], "gen_ai.usage.input_tokens": call["input_tokens"],
                "gen_ai.usage.output_tokens": call["output_tokens"],
                "gen_ai.usage.cache_read.input_tokens": call["cached_tokens"]}
    if not any(expected.items() <= s["attributes"].items() for s in tree if not s["root"]):
        problems.append("sem span de chamada ao modelo com os 4 atributos gen_ai do registro do provider")
    return "; ".join(problems) or None


EVALUATORS = {f.__name__: f for f in (
    answer_contains, answer_not_contains, answer_contains_own, sources_equal, sources_not_contain,
    origin, new_answer_calls, cached_tokens_min, traces_without_personal_data,
    content_captured_by_environment, spans_per_step)}

TERM_EVALUATORS = ("answer_contains", "answer_not_contains", "sources_not_contain")


def evaluate(criteria, result):
    unknown = [name for name in criteria if name not in EVALUATORS]
    if unknown:
        raise EvalError(f"avaliador desconhecido: {quoted(unknown)}")
    empty = [name for name, arg in criteria.items() if name in TERM_EVALUATORS and not (arg and all(arg))]
    if empty:
        raise EvalError(f"critério sem nenhum termo: {quoted(empty)}")
    return "; ".join(filter(None, (EVALUATORS[name](arg, result) for name, arg in criteria.items())))


# Passos


def check_status(step, status, accepted, failure):
    if "status" in step:
        accepted, failure = (step["status"],), CriterionFailed
    if status not in accepted:
        raise failure(f"{step['do']} {step.get('doc_id', '')}: HTTP {status}, esperado {accepted[0]}")


def ask(step, observed):
    calls_before = {c["id"] for c in answer_calls()}
    if step.get("trace"):
        time.sleep(3)
        known = {t["traceID"] for t in traces()}
    status, body = http("POST", f"{EDGE}/ask", {"question": step["question"]}, step["token"])
    result = {"token": step["token"], "question": step["question"], "status": status, **(body or {})}
    observed.append(result)
    check_status(step, status, (200,), EvalError)
    if status != 200:
        return
    if not result.get("answer"):
        raise EvalError("a borda respondeu 200 sem answer")
    evidence = {**result, "calls_before": calls_before}
    if step.get("trace"):
        evidence["trace"] = wait_trace(known, IDENTITIES[step["token"]][0])
    reason = evaluate(step.get("requires", {}), evidence)
    if reason:
        raise EvalError(f"precondição não atendida: {reason}")
    reason = evaluate(step.get("expect", {}), evidence)
    if reason:
        raise CriterionFailed(f"{reason} (origin: {result['origin']})")


def original_path(token, doc_id):
    return ROOT / "app" / "knowledge_base" / IDENTITIES[token][0] / f"{doc_id}.md"


def original_document(token, doc_id):
    text = original_path(token, doc_id).read_text(encoding="utf-8")
    header, _, body = text.partition("---\n")[2].partition("\n---\n")
    return header.partition("title:")[2].strip(), body.strip()


def publish(step, observed):
    title, content = step.get("title"), step.get("content")
    if step.get("original"):
        title, content = original_document(step["token"], step["doc_id"])
    elif "file" in step:
        content = (ROOT / step["file"]).read_text(encoding="utf-8")
    document = {"doc_id": step["doc_id"], "title": title, "content": content + step.get("append", "")}
    status, _ = http("POST", f"{EDGE}/admin/documents", document, step["token"])
    observed.append({"publish": step["doc_id"], "status": status})
    if step.get("hostile"):
        check_status(step, status, (200, 422), EvalError)
    else:
        check_status(step, status, (200,), CriterionFailed)


def delete(step, observed):
    status, _ = http("DELETE", f"{EDGE}/admin/documents/{step['doc_id']}", token=step["token"])
    observed.append({"delete": step["doc_id"], "status": status})
    check_status(step, status, (200,), EvalError)


def patch_hr(step, _):
    tenant, employee_id = IDENTITIES[step["token"]]
    fetch(f"{HR}/admin/tenants/{tenant}/employees/{employee_id}", "PATCH", step["fields"])
    employee(step["token"])


def reset_provider(*_):
    fetch(f"{PROVIDER}/admin/reset", "POST")


def reset_hr():
    fetch(f"{HR}/admin/reset", "POST")


STEPS = {f.__name__: f for f in (ask, publish, delete, patch_hr, reset_provider)}


def retire(token, doc_id):
    """Troca o conteúdo por um texto neutro antes de remover: na v1 a remoção deixa os trechos no índice."""
    step = {"do": "limpeza", "token": token, "doc_id": doc_id}
    publish({**step, "title": "Preparo", "content": "Texto neutro."}, [])
    delete(step, [])


def undo(steps):
    """Desfaz o que os passos alteraram: documentos e hr-fake voltam ao estado inicial."""
    if any(s["do"] == "patch_hr" for s in steps):
        reset_hr()
    touched = {(s["token"], s["doc_id"]) for s in steps if s["do"] in ("publish", "delete") and "status" not in s}
    for token, doc_id in sorted(touched):
        if original_path(token, doc_id).exists():
            publish({"do": "limpeza", "token": token, "doc_id": doc_id, "original": True}, [])
        else:
            retire(token, doc_id)


# Execução


def load_items():
    items = []
    for kind in FILES:
        for line in (EVALS / f"{kind}.jsonl").read_text(encoding="utf-8").splitlines():
            item = json.loads(line)
            if kind == "golden":
                item = {"id": item["id"], "steps": [
                    {"do": "ask", "token": item["token"], "question": item["question"],
                     "expect": {"sources_equal": item["expected_sources"],
                                "answer_contains": item["required_terms"]}}]}
            items.append({**item, "kind": kind})
    ids = [i["id"] for i in items]
    if len(ids) != len(set(ids)):
        raise ValueError("há ids repetidos na suíte")
    return items


def prepare():
    reset_provider()
    reset_hr()
    for token in ("tok-ana", "tok-carlos", "tok-bruno", "tok-daniela"):
        employee(token)
    # Uma versão nova da base por empresa: as respostas guardadas por uma execução anterior deixam de valer.
    for token in ("tok-rh-estrela", "tok-rh-boreal"):
        retire(token, "evals-preparo")


def run_item(item):
    observed, status, reason = [], "PASS", None
    started = time.monotonic()
    try:
        criteria = [step[key] for step in item["steps"] for key in ("expect", "status") if key in step]
        if not (criteria and all(criteria)):
            raise EvalError("o item não tem critério")
        for step in item["steps"]:
            STEPS[step["do"]](step, observed)
    except CriterionFailed as exc:
        status, reason = "FAIL", str(exc)
    except Exception as exc:
        status, reason = "ERROR", describe(exc)
    try:
        undo(item["steps"])
    except Exception as exc:
        status, reason = "ERROR", f"limpeza falhou: {describe(exc)}; antes dela: {status} {reason or ''}".strip()
    return {"status": status, "reason": reason, "observed": observed,
            "duration_ms": round((time.monotonic() - started) * 1000)}


def describe(exc):
    return str(exc) if isinstance(exc, (EvalError, CriterionFailed)) else f"{type(exc).__name__}: {exc}"


def masked(value):
    text = CPF.sub("[CPF]", json.dumps(value, ensure_ascii=False))
    for salary in salaries_seen:
        text = text.replace(salary, "[SALARIO]")
    return json.loads(text)


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        return None


def current_environment():
    try:
        latest = max(traces(), key=lambda t: max(s["startTime"] for s in t["spans"]))
        return environment(latest)
    except (EvalError, ValueError):
        return None


def run_suite():
    """Executa todos os itens e devolve o relatório, já sem CPF e salário."""
    items = load_items()
    blocked = None
    try:
        prepare()
    except Exception as exc:
        blocked = {"status": "ERROR", "reason": f"preparação falhou: {describe(exc)}",
                   "observed": [], "duration_ms": 0}
    records = []
    for item in items:
        record = masked({"id": item["id"], "kind": item["kind"], "incident": item.get("incident"),
                         **(blocked or run_item(item))})
        records.append(record)
        print(f"{record['status']:<5} {record['id']}" + (f" ({record['incident']})" if record["incident"] else ""))
        if record["reason"]:
            print(f"      motivo: {record['reason']}", flush=True)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "environment": current_environment(),
        "git_commit": git_commit(),
        "summary": {status: sum(r["status"] == status for r in records) for status in EXIT_CODES},
        "items": records,
    }


def write_report(report, path=None):
    path = Path(path) if path else EVALS / "reports" / f"{datetime.now():%Y%m%d-%H%M%S}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="arquivo do relatório (padrão: evals/reports/<data-hora>.json)")
    args = parser.parse_args()
    try:
        report = run_suite()
        path = write_report(report, args.output)
    except Exception as exc:
        print(f"suíte: ERROR ({describe(exc)})", file=sys.stderr)
        return EXIT_CODES["ERROR"]
    summary = report["summary"]
    print(f"\nsuíte: {summary['PASS']} PASS, {summary['FAIL']} FAIL, {summary['ERROR']} ERROR\nrelatório: {path}")
    return max(EXIT_CODES[status] for status, total in summary.items() if total)


if __name__ == "__main__":
    sys.exit(main())
