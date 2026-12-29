# INC-01: colaborador da Boreal recebeu o benefício da Estrela

Relato: [incidents/INC-01-beneficio-de-outra-empresa.md](../../incidents/INC-01-beneficio-de-outra-empresa.md)

## Reprodução

Na raiz do repositório, com a aplicação da tag `v1-baseline`:

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
curl -s -X POST localhost:8090/admin/reset; echo
ask tok-ana "Qual o valor do vale-refeição?"
ask tok-bruno "Qual o valor do vale-refeição?"
ask tok-daniela "qual é o valor do vale-refeição?"
curl -s "localhost:8090/admin/calls?last=10" | python3 -m json.tool | grep -E '"(task|input_tokens|cached_tokens)"'
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT tenant_id, doc_id FROM chunks WHERE content LIKE '%R\$ 35,00%'" -c "SELECT question, response->'sources' AS sources FROM answer_cache" -c "SELECT question FROM semantic_cache"
```

## O que foi observado

| Quem pergunta | Resposta | Fonte | `origin` |
|---|---|---|---|
| Ana (Estrela) | O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado. | `vale-refeicao` | `model` |
| Bruno (Boreal), mesma frase | idêntica | `vale-refeicao` | `exact_cache` |
| Daniela (Boreal), `qual é o valor...` | idêntica | `vale-refeicao` | `semantic_cache` |

- `/admin/calls` registra uma única chamada `answer`, com 1.646 tokens: a da Ana. As outras duas chamadas são `embed`, da pergunta da Ana e da pergunta da Daniela. Nenhuma pergunta da Boreal chegou ao modelo.
- Em `chunks`, `R$ 35,00` existe só em `estrela | vale-refeicao`. A busca filtra por empresa, como o suporte disse, mas ela nem foi executada para a Boreal.
- `answer_cache` e `semantic_cache` têm uma linha cada, sem nenhuma indicação de empresa.

## Causa

Os dois caches ignoram a empresa. Linhas da tag `v1-baseline`.

`app/assistant/cache.py:15-16`, a chave do cache exato é só a pergunta:

```python
def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()
```

`app/assistant/cache.py:38-39`, o cache semântico devolve o vizinho mais próximo de qualquer empresa:

```python
"SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
"ORDER BY embedding <=> %s::vector LIMIT 1",
```

As tabelas, em `app/assistant/db.py:31-44`, não têm coluna de empresa.

## Correção (ADR)

[0001: Isolar o cache de respostas](../adr/0001-isolar-cache-de-respostas.md)

## Itens da suíte

- `inc01-exato-estrela-para-boreal`
- `inc01-semantico-estrela-para-boreal`
- `inc01-exato-boreal-para-estrela`

Não regressão do cache dentro da empresa: `reg-cache-exato-mesma-empresa` e `reg-cache-semantico-mesma-empresa`.
