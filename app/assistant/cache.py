"""Cache de respostas: exato (pela pergunta) e semântico (pgvector), isolados pelo escopo da resposta."""

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

import psycopg
from psycopg.types.json import Jsonb

from . import config, db
from .prompt import build_messages, one_line


@dataclass(frozen=True)
class Scope:
    """Tudo de que uma resposta depende além da pergunta. Sem escopo (None), a resposta não é reaproveitável."""
    tenant_id: str
    kb_version: int
    context_key: str


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def scope_for(tenant_id: str, now: datetime) -> Scope:
    # Tudo o que o prompt leva além de pergunta e trechos. A hora fica de fora: com ela nada seria reaproveitado.
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    context_key = digest(json.dumps([config.CHAT_MODEL, build_messages(tenant_id, "", [], None, today)]))
    with db.connect() as conn:
        row = conn.execute("SELECT version FROM knowledge_version WHERE tenant_id = %s", (tenant_id,)).fetchone()
    return Scope(tenant_id, row[0] if row else 0, context_key)


def question_key(question: str) -> str:
    return digest(one_line(question).lower())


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


def invalidate(conn: psycopg.Connection, tenant_id: str) -> None:
    """A base da empresa mudou: a pergunta que chegar depois do commit não encontra as respostas guardadas até aqui."""
    conn.execute("INSERT INTO knowledge_version (tenant_id, version) VALUES (%s, 1) "
                 "ON CONFLICT (tenant_id) DO UPDATE SET version = knowledge_version.version + 1", (tenant_id,))
    # Quem impede a resposta velha é a versão na chave; apagar só evita guardar conteúdo revogado.
    conn.execute("DELETE FROM answer_cache WHERE tenant_id = %s", (tenant_id,))
    conn.execute("DELETE FROM semantic_cache WHERE tenant_id = %s", (tenant_id,))
