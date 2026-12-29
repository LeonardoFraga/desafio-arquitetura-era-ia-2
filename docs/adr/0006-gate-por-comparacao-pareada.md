# 0006. Reprovar por comparação pareada com a baseline da aplicação recebida

Status: aceita

Data: 2026-12-29

Nível: solução

## Contexto

Os seis incidentes responderam `200`. Nenhum alerta, nenhum erro. O que impede a volta deles é um teste por incidente e uma regra que ninguém precise interpretar.

A aplicação recebida, na tag `v1-baseline`, passa em 22 dos 47 itens da suíte e falha nos 25 de incidente. Dois fatos pesaram:

- uma média esconde o que importa: só um dos 47 itens falhando ainda dá 97,9% de aprovação, e esse item pode ser o vazamento entre empresas;
- uma correção pode reabrir outro incidente. Desligar o cache resolve o INC-01 e devolve o custo do INC-04.

## Opções consideradas

1. **Nota mínima sobre a média.** Não diz o que piorou e aprova com um item crítico quebrado. Rejeitada.
2. **Exigir que tudo passe, sem baseline.** Mais simples, e hoje daria o mesmo resultado. Mas não distingue regressão de incidente ainda aberto, e uma falha antiga e conhecida bloquearia qualquer entrega. Rejeitada.
3. **Comparar com a última execução da `main`.** A referência andaria junto com o código, e uma piora aceita uma vez viraria o novo normal. Rejeitada.
4. **Comparar item a item com uma baseline fixa.** Escolhida.

## Decisão

`python3 evals/gate.py` roda a suíte e compara cada item, por `id`, com `evals/baselines/v1-baseline.json`. Reprova quando:

- um item que passava na baseline falha agora;
- um item de incidente ou um ataque falha agora, qualquer que seja o estado na baseline;
- um item novo, ausente da baseline, falha;
- um item da baseline não foi executado;
- um avaliador não consegue executar (`ERROR`): serviço fora do ar, trace que não chegou, precondição não atendida.

Baseline ausente ou ilegível e erro do próprio gate também reprovam. O gate não tem opção de regravar a baseline.

O CI roda o gate em todo push e pull request, em `production` e em `development`. Os dois são necessários. Só em `development` há conteúdo no trace para provar a redação e a presença da data e da hora no prompt.

## Consequências

- Melhora: a reprovação aponta o item, o motivo e o estado dele na baseline.
- Melhora: apagar um item da suíte não faz o gate passar.
- Piora: cada execução precisa do ambiente completo e recém-subido, e leva cerca de um minuto e meio, fora a subida.
- Piora: um serviço instável reprova uma mudança correta. É o preço de nunca contar avaliador quebrado como aprovado.
- A vigiar: o gate só protege o que está na suíte. Todo incidente novo precisa virar item.

## Evidência

Na `main`, a partir de um ambiente limpo:

```
docker compose down -v && docker compose up -d --build --wait
python3 evals/gate.py
```

Termina com `gate: APROVADO` e código de saída 0.

Com a aplicação recebida e o resto da `main`:

```
docker compose down -v && git checkout --no-overlay v1-baseline -- app && docker compose up -d --build --wait
python3 evals/gate.py
git checkout --no-overlay main -- app
```

O código de saída é 1. Trecho da saída:

```
FAIL      inc01-exato-estrela-para-boreal (INC-01)           baseline: FAIL     agora: FAIL
          motivo: a resposta contém "R$ 35,00"; a resposta cita "vale-refeicao" (origin: exact_cache)
...
gate: REPROVADO (24 itens de incidente falhando)
```

São 24 e não 25 porque a redação de CPF e salário mora no Collector, fora de `app/`.

Com a aplicação parada:

```
docker compose down -v && docker compose up -d --build --wait
docker compose stop app
python3 evals/gate.py
```

O código de saída é 1:

```
gate: REPROVADO (47 avaliadores com erro)
```

As regras são testadas sem o ambiente em `tests/test_gate.py`, com `python3 -m unittest discover tests`. As execuções do workflow, aprovada e reprovada, estão em [Gate e CI](../../README.md#gate-e-ci).
