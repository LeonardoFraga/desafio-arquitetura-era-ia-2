# 0003. Manter o prefixo do prompt estático e enviar a data e a hora depois dele

Status: aceita

Data: 2026-12-29

Nível: software

## Contexto

No [INC-04](../incidents/INC-04.md), o custo por dia passou de US$ 1,59 para US$ 5,43 em 12/08, com praticamente o mesmo número de chamadas e nenhum erro. Naquele dia, a aplicação passou a enviar a data e a hora no início das instruções do modelo.

O cache de prompt do provider compara prefixos. Exige 1.024 tokens em comum com uma chamada dos últimos 5 minutos, conta em blocos de 128 e cobra a parte repetida a 10% do preço. Com a hora na primeira linha, o prefixo mudava em toda chamada, e `cached_tokens` era sempre 0.

O modelo precisa continuar recebendo a data e a hora em toda chamada.

## Opções consideradas

1. **Enviar só a data, no início das instruções.** O prefixo ficaria estável durante o dia, mas o modelo perderia a hora, que faz parte da funcionalidade. Rejeitada.
2. **Manter a data e a hora na mensagem de system, no final.** Daria o mesmo ganho hoje. Mas a mensagem deixaria de ser constante, e qualquer instrução acrescentada depois da data ficaria fora do cache sem ninguém perceber. Rejeitada.
3. **System constante, e tudo o que varia na mensagem de user.** Escolhida.

## Decisão

Em `app/assistant/prompt.py`, a mensagem de system é a constante `MANUAL`, igual em toda chamada e para as duas empresas. Pergunta, nome da empresa, data e hora, dados do colaborador e trechos vão na mensagem de user, nessa ordem.

A conta, com 1 token a cada 4 caracteres, como o provider simulado conta:

| Parte fixa do prompt | Caracteres |
|---|---|
| marcador da mensagem de system | 11 |
| `MANUAL` | 5.759 |
| quebra de linha e marcador da mensagem de user | 10 |
| `TASK: answer` e `QUESTION: `, com a quebra de linha | 23 |
| Total | 5.803 |

5.803 / 4 = 1.450 tokens. Em blocos de 128, são 11 blocos: **1.408 tokens lidos do cache**.

Custo da segunda de duas perguntas seguidas, medido em `/admin/calls`, com entrada a US$ 2,50, entrada em cache a US$ 0,25 e saída a US$ 10,00 por milhão de tokens:

| | Entrada | Em cache | Saída | Conta | Custo | Duração |
|---|---|---|---|---|---|---|
| Antes | 1.643 | 0 | 41 | (1.643 × 2,50 + 41 × 10) / 1.000.000 | US$ 0,0045175 | 1.372 ms |
| Depois | 1.642 | 1.408 | 41 | (234 × 2,50 + 1.408 × 0,25 + 41 × 10) / 1.000.000 | US$ 0,0013470 | 806 ms |

A chamada fica 70% mais barata e volta ao custo por chamada anterior a 12/08 (US$ 1,59 / 1.180 = US$ 0,00135).

## Consequências

- Melhora: custo e latência caem, e o prefixo é o mesmo para todas as empresas.
- Limite: a primeira chamada depois de 5 minutos sem uso paga o preço cheio.
- A vigiar: qualquer valor variável colocado em `MANUAL` desfaz o ganho sem gerar erro. O span da chamada traz `gen_ai.usage.cache_read.input_tokens`, e a suíte reprova abaixo de 1.024.
- A vigiar: a folga é de 426 tokens. Se as instruções encolherem mais que isso, o cache do provider deixa de valer.

## Evidência

Num ambiente limpo:

```
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
curl -s -X POST localhost:8090/admin/reset; echo
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10" | python3 -c 'import json, sys; [print(c["input_tokens"], c["cached_tokens"], c["output_tokens"], c["cost_usd"]) for c in json.load(sys.stdin) if c["task"] == "answer"]'
```

Da chamada mais recente para a mais antiga:

```
1642 1408 41 0.001347
1656 0 35 0.00449
```

Itens da suíte para o INC-04: `inc04-prefixo-reaproveitado`. A presença da data e da hora atuais é conferida em `development` por `inc06-conteudo-por-ambiente`. Para vê-las no trace, siga a evidência do [ADR 0005](0005-captura-por-ambiente-e-redacao-no-collector.md).
