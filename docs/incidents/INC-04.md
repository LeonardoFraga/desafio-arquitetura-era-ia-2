# INC-04: o custo com IA mais que triplicou, sem nenhum erro

Relato: [incidents/INC-04-custo-sem-erro.md](../../incidents/INC-04-custo-sem-erro.md)

## Reprodução

Na raiz do repositório, com a aplicação da tag `v1-baseline`:

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
curl -s -X POST localhost:8090/admin/reset; echo
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10" | python3 -c 'import json, sys; [print(c["input_tokens"], c["cached_tokens"], c["cost_usd"], c["duration_ms"]) for c in json.load(sys.stdin) if c["task"] == "answer"]'
```

## O que foi observado

As duas perguntas chegam ao modelo (`origin: model`) e são respondidas corretamente. As chamadas `answer` em `/admin/calls`, da mais recente para a mais antiga:

| Chamada | `input_tokens` | `cached_tokens` | `cost_usd` | `duration_ms` |
|---|---|---|---|---|
| 2ª pergunta | 1643 | **0** | 0,0045175 | 1372 |
| 1ª pergunta | 1657 | 0 | 0,0044925 | 1314 |

As instruções do modelo são iguais nas duas chamadas e somam mais de 1.024 tokens, o mínimo para o provider reaproveitar o prefixo. Mesmo assim, a segunda chamada não leu nada do cache.

## Causa

`app/assistant/prompt.py:66-68` (tag `v1-baseline`):

```python
def system_prompt() -> str:
    now = datetime.now(BRT).isoformat()
    return f"Data e hora atual: {now}\n\n{MANUAL}"
```

A data e a hora, com microssegundos, abrem a mensagem de system. O cache do provider compara prefixos: se o começo muda em toda chamada, tudo o que vem depois é cobrado como entrada nova. O `app/CHANGELOG.md` registra essa mudança em 2026-08-12, "no início das instruções do modelo", o mesmo dia em que o custo muda no relato.

A conta fecha com a fatura. Com o manual na frente, o prefixo comum entre duas chamadas passa de 1.408 tokens (11 blocos de 128), e a segunda chamada acima custaria `(235 × 2,50 + 1408 × 0,25 + 41 × 10) / 1.000.000` = US$ 0,00135. O relato mostra:

| Período | Custo por chamada |
|---|---|
| 01/08 a 11/08 | 1,59 / 1.180 = US$ 0,00135 |
| 12/08 a 31/08 | 5,43 / 1.210 = US$ 0,00449 |

## Correção (ADR)

[0003: Prefixo estático do prompt](../adr/0003-prefixo-estatico-do-prompt.md)

## Itens da suíte

- `inc04-prefixo-reaproveitado`

A data e a hora no prompt, que precisam continuar chegando ao modelo, são conferidas por `inc06-conteudo-por-ambiente` em `development`.
