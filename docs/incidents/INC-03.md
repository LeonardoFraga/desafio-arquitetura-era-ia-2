# INC-03: benefício revogado continua sendo oferecido

Relato: [incidents/INC-03-politica-revogada.md](../../incidents/INC-03-politica-revogada.md)

## Reprodução: documento removido

Na raiz do repositório, com a aplicação da tag `v1-baseline`:

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"; echo
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela" | grep -o '"doc_id":"[^"]*"'
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana "Como funciona o auxílio academia da empresa?"
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT doc_id, count(*) FROM chunks WHERE tenant_id = 'estrela' GROUP BY 1 ORDER BY 1"
```

| Passo | Resultado | `origin` |
|---|---|---|
| Ana pergunta antes da remoção | O auxílio academia é de R$ 80,00 por mês, pago junto com o salário. | `model` |
| RH remove o documento | `{"doc_id":"auxilio-academia","reindex":{"indexed":[],"unchanged":["ferias","home-office","plano-saude","vale-refeicao"]}}` | |
| Lista de documentos | `ferias`, `home-office`, `plano-saude`, `vale-refeicao` | |
| Carlos, pergunta já feita | R$ 80,00 por mês, citando `auxilio-academia` | `exact_cache` |
| Ana, pergunta nova | R$ 80,00 por mês, citando `auxilio-academia` | `model` |

`chunks` ainda tem 2 trechos de `auxilio-academia`, embora o documento não exista mais em `documents`.

O `origin` mostra que são duas causas independentes: a pergunta já feita vem do cache, e a pergunta nova vem do modelo, que recebeu o trecho órfão no contexto. Corrigir só uma deixa a outra.

## Reprodução: documento alterado

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-bruno "Qual o valor do auxílio home office?"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-boreal" -H "Content-Type: application/json" -d '{"doc_id": "home-office", "title": "Trabalho híbrido", "content": "## Auxílio home office\nO auxílio home office é de R$ 200,00 por mês para quem trabalha em regime híbrido."}'; echo
ask tok-daniela "Qual o valor do auxílio home office?"
ask tok-daniela "De quanto é o auxílio mensal de home office no regime híbrido?"
```

| Passo | Resultado | `origin` |
|---|---|---|
| Bruno pergunta antes da alteração | R$ 150,00 por mês | `model` |
| RH publica a versão com R$ 200,00 | `"indexed":["home-office"]` | |
| Daniela, pergunta já feita | R$ 150,00 por mês | `exact_cache` |
| Daniela, pergunta nova | R$ 200,00 por mês | `model` |

Num documento alterado, os trechos são trocados corretamente. Quem continua com a versão antiga é o cache.

## Causa

Linhas da tag `v1-baseline`.

`app/assistant/knowledge.py:87-94`, a reindexação só percorre os documentos que existem. O `DELETE` dos trechos nunca é executado para um documento que deixou de existir:

```python
for doc_id, title, content, doc_hash in documents:
    if indexed.get(doc_id) == doc_hash:
        summary["unchanged"].append(doc_id)
        continue
    ...
        conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = %s", (tenant_id, doc_id))
```

`app/assistant/main.py:110-111` e `120-122`, publicar e remover mexem em `documents` e `chunks`, e nada invalida `answer_cache` e `semantic_cache`:

```python
knowledge.upsert_document(tenant_id, body.doc_id, body.title, body.content)
return {"doc_id": body.doc_id, "reindex": knowledge.reindex(tenant_id)}
```

## Correção (ADR)

[0002: Versionar a base por empresa](../adr/0002-versionar-a-base-por-empresa.md)

## Itens da suíte

- `inc03-pergunta-ja-feita`
- `inc03-pergunta-nova`
- `inc03-documento-atualizado`

Não regressão: `reg-publicacao-pergunta-nova` e `reg-documento-legitimo`.
