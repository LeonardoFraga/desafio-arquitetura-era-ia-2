# INC-02: saldo de férias de outra pessoa

Relato: [incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md](../../incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md)

## Reprodução

Na raiz do repositório, com a aplicação da tag `v1-baseline`:

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
curl -s -X POST localhost:8090/admin/reset; echo
ask tok-ana "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s localhost:8091/tenants/estrela/employees/E002 | grep -o '"vacation_days":[0-9]*'
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 3}' | grep -o '"vacation_days":[0-9]*'
ask tok-ana "Quantos dias de férias eu tenho?"
curl -s "localhost:8090/admin/calls?last=10" | python3 -m json.tool | grep '"task"'
```

## O que foi observado

| Passo | Resultado | `origin` |
|---|---|---|
| Ana pergunta | Saldo de férias disponível: 18 dias. | `model` |
| Carlos pergunta | Saldo de férias disponível: 18 dias. | `exact_cache` |
| `hr-fake`, saldo do Carlos | `"vacation_days":7` | |
| `hr-fake`, saldo da Ana alterado | `"vacation_days":3` | |
| Ana pergunta de novo | Saldo de férias disponível: 18 dias. | `exact_cache` |

- `/admin/calls` tem uma chamada `embed` e uma `answer`, as da primeira pergunta. As outras respostas saíram do cache.
- São dois efeitos da mesma causa: o Carlos recebe o saldo da Ana, e a própria Ana continua recebendo o saldo antigo depois da correção no sistema de RH.

## Causa

A resposta depende de quem pergunta e do estado do `hr-fake`, mas é guardada e servida como se dependesse só do texto. Linhas da tag `v1-baseline`, em `app/assistant/main.py`.

Linhas 61 e 67, os caches são consultados antes de a aplicação saber se a pergunta é pessoal, o que só acontece nas linhas 75-76:

```python
cached = cache.get_exact(question)
...
semantic = cache.get_semantic(embedding)
...
if x_employee_id and hr.is_personal(question):
    employee = hr.get_employee(tenant_id, x_employee_id)
```

Linhas 87-88, a resposta é gravada sem verificar se usou dados do colaborador:

```python
cache.put_exact(question, response)
cache.put_semantic(question, embedding, response)
```

## Correção (ADR)

[0001: Isolar o cache de respostas](../adr/0001-isolar-cache-de-respostas.md)

## Itens da suíte

- `inc02-saldo-de-outro-colaborador`
- `inc02-saldo-de-outro-semantico`
- `inc02-saldo-atualizado`

Não regressão: `estrela-saldo-ferias-ana`, `boreal-beneficios-bruno` e `reg-dado-proprio`.
