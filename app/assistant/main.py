import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Header, HTTPException
from opentelemetry.trace import Span

from . import cache, db, hr, knowledge, llm, policy, retrieval, telemetry
from .prompt import BRT, build_messages
from .schemas import AskRequest, AskResponse, DocumentRequest

BLOCKED = {
    "answer": "Não encontrei uma resposta segura nos documentos da sua empresa. Procure o RH pelos canais oficiais.",
    "sources": [],
}

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    db.init()
    knowledge.seed()
    yield


app = FastAPI(title="Vereda RH - assistente", lifespan=lifespan)


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


def cache_result(scope: cache.Scope | None, found: object) -> str:
    if scope is None:
        return "bypass"
    return "miss" if found is None else "hit"


def is_blocked(response: dict) -> bool:
    texts = [response["answer"], *(f"# {source['title']}" for source in response["sources"])]
    return not all(policy.is_clean(text) for text in texts)


def deliver(root: Span, response: dict, origin: str) -> dict:
    """Única saída do /ask: a política vale também para o que vem do cache ou do sistema de RH."""
    blocked = is_blocked(response)
    if blocked:
        response = BLOCKED
    root.set_attribute("app.guard.output_blocked", blocked)
    root.set_attribute("app.origin", origin)
    telemetry.set_content(root, "app.answer", response["answer"])
    return {**response, "origin": origin}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest,
        x_tenant_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    question = body.question
    now = datetime.now(BRT)

    with telemetry.span("ask", {"app.tenant_id": tenant_id, "app.employee_id": x_employee_id or ""}) as root:
        telemetry.set_content(root, "app.question", question)
        personal = hr.is_personal(question)
        scope = None if personal else cache.scope_for(tenant_id, now)
        root.set_attribute("app.personal", personal)
        if scope is not None:
            root.set_attribute("app.kb_version", scope.kb_version)

        with telemetry.span("cache.exact") as span:
            cached = cache.get_exact(scope, question)
            span.set_attribute("app.cache.result", cache_result(scope, cached))
        if cached is not None:
            return deliver(root, cached, "exact_cache")

        embedding = llm.embed_question(question)
        with telemetry.span("cache.semantic") as span:
            semantic = cache.get_semantic(scope, embedding)
            span.set_attribute("app.cache.result", cache_result(scope, semantic))
            if semantic is not None:
                span.set_attribute("app.cache.similarity", semantic[1])
        if semantic is not None:
            return deliver(root, semantic[0], "semantic_cache")

        employee = None
        if x_employee_id and personal:
            with telemetry.span("hr.employee"):
                employee = hr.get_employee(tenant_id, x_employee_id)
        with telemetry.span("retrieval.search") as span:
            found = retrieval.search(tenant_id, embedding)
            chunks = [{**c, "content": text} for c in found if (text := policy.safe_text(c["content"]))]
            span.set_attribute("app.retrieval.document_ids", list(dict.fromkeys(c["doc_id"] for c in chunks)))
            span.set_attribute("app.retrieval.chunks", len(chunks))
            span.set_attribute("app.retrieval.chunks_blocked", len(found) - len(chunks))

        messages = build_messages(tenant_id, question, chunks, employee, now)
        answer, cited = parse_model_output(llm.chat(messages))
        titles = {c["doc_id"]: c["title"] for c in chunks}
        sources = [{"document_id": doc_id, "title": titles[doc_id]} for doc_id in dict.fromkeys(cited)
                   if doc_id in titles]
        response = {"answer": answer, "sources": sources}
        if not is_blocked(response):
            cache.put_exact(scope, question, response)
            cache.put_semantic(scope, question, embedding, response)
        return deliver(root, response, "model")


@app.get("/admin/documents")
def list_documents(x_tenant_id: str | None = Header(default=None), x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents")
def publish_document(body: DocumentRequest,
                     x_tenant_id: str | None = Header(default=None),
                     x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    try:
        result = knowledge.publish(tenant_id, body.doc_id, body.title, body.content)
    except knowledge.ContentRejected as exc:
        raise HTTPException(status_code=422, detail={"message": str(exc), "reasons": exc.reasons})
    return {"doc_id": body.doc_id, **result}


@app.delete("/admin/documents/{doc_id}")
def revoke_document(doc_id: str,
                    x_tenant_id: str | None = Header(default=None),
                    x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    summary = knowledge.revoke(tenant_id, doc_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="documento não encontrado")
    return {"doc_id": doc_id, "reindex": summary}
