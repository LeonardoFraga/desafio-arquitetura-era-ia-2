"""Cache de respostas: exato (pela pergunta) e semântico (pgvector), isolados pelo escopo da resposta."""

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime

from psycopg.types.json import Jsonb

from . import config, db
from .prompt import MANUAL


@dataclass(frozen=True)
class Scope:
    """Tudo de que uma resposta depende além da pergunta. Sem escopo (None), a resposta não é reaproveitável."""
    tenant_id: str
    kb_version: int
    context_key: str


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def scope_for(tenant_id: str, now: datetime) -> Scope:
    # O modelo recebe a data: uma resposta sobre prazo só vale no dia em que foi gerada.
    context_key = digest(f"{now.date()}\n{config.CHAT_MODEL}\n{MANUAL}")
    with db.connect() as conn:
        row = conn.execute("SELECT version FROM knowledge_version WHERE tenant_id = %s", (tenant_id,)).fetchone()
    return Scope(tenant_id, row[0] if row else 0, context_key)


def question_key(question: str) -> str:
    return digest(re.sub(r"\s+", " ", question).strip().lower())


def get_exact(scope: Scope | None, question: str) -> dict | None:
    if scope is None:
        return None
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response FROM answer_cache "
            "WHERE tenant_id = %s AND kb_version = %s AND context_key = %s AND question_key = %s",
            (scope.tenant_id, scope.kb_version, scope.context_key, question_key(question)),
        ).fetchone()
    return row[0] if row else None


def put_exact(scope: Scope | None, question: str, response: dict) -> None:
    if scope is None:
        return
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO answer_cache (tenant_id, kb_version, context_key, question_key, question, response) "
            "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (tenant_id, kb_version, context_key, question_key) "
            "DO UPDATE SET response = EXCLUDED.response, created_at = NOW()",
            (scope.tenant_id, scope.kb_version, scope.context_key, question_key(question), question,
             Jsonb(response)),
        )


def get_semantic(scope: Scope | None, embedding: list[float]) -> tuple[dict, float] | None:
    if scope is None:
        return None
    vector = db.vector_literal(embedding)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "WHERE tenant_id = %s AND kb_version = %s AND context_key = %s ORDER BY embedding <=> %s::vector LIMIT 1",
            (vector, scope.tenant_id, scope.kb_version, scope.context_key, vector),
        ).fetchone()
    if row and row[1] >= config.SEMANTIC_CACHE_THRESHOLD:
        return row[0], float(row[1])
    return None


def put_semantic(scope: Scope | None, question: str, embedding: list[float], response: dict) -> None:
    if scope is None:
        return
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO semantic_cache (tenant_id, kb_version, context_key, question, embedding, response) "
            "VALUES (%s, %s, %s, %s, %s::vector, %s)",
            (scope.tenant_id, scope.kb_version, scope.context_key, question, db.vector_literal(embedding),
             Jsonb(response)),
        )
