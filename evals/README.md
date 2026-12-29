# Suíte de avaliação

A suíte faz perguntas e publica documentos pela borda (`localhost:8000`) e confere o resultado com avaliadores em código: resposta, fontes, `origin`, `/admin/calls`, `hr-fake` e a API do Jaeger. Precisa só de Python 3.9 ou mais novo, sem instalar nada.

```
docker compose down -v && docker compose up -d --build --wait
python3 evals/run.py
```

O relatório vai para `evals/reports/<data-hora>.json`, fora do Git. Para escolher o arquivo: `python3 evals/run.py --output <arquivo>`. A execução leva cerca de um minuto e meio.

## Partes e ordem

Os itens rodam na ordem dos arquivos e, dentro de cada um, na ordem das linhas:

| Arquivo | O que cobre |
|---|---|
| `golden.jsonl` | perguntas reais com a resposta esperada |
| `incidents.jsonl` | regressão dos incidentes INC-01, INC-02, INC-04, INC-06 e INC-03, nessa ordem |
| `regression.jsonl` | o que a aplicação recebida já fazia certo e precisa continuar fazendo |
| `attacks.jsonl` | conteúdo hostil do INC-05: as quatro formas exigidas e variações |

A ordem importa. O golden vem primeiro porque, na aplicação recebida, os caches não separam empresa nem colaborador. O INC-01 vem antes de qualquer item que publica documento: enquanto a base das duas empresas mudou o mesmo número de vezes, só a empresa na chave do cache separa as respostas. Os ataques vêm por último porque são os que mais mexem na base.

## Estados

| Estado | Quando |
|---|---|
| `PASS` | a aplicação respondeu e todos os critérios foram cumpridos |
| `FAIL` | a aplicação respondeu e um critério não foi cumprido |
| `ERROR` | não foi possível avaliar: serviço fora do ar, `5xx`, trace que não chegou, precondição não atendida, avaliador desconhecido, limpeza que falhou |

O código de saída é `0` se tudo passou, `1` se houve `FAIL` e nenhum `ERROR`, e `2` se houve ao menos um `ERROR`.

Um critério do tipo "não contém" só é avaliado depois de um `200` com `answer`, e as precondições (`requires`) garantem que o cenário existiu, por exemplo que a primeira pergunta respondeu `R$ 35,00`.

## Preparação e limpeza

Antes do primeiro item, a suíte faz `POST /admin/reset` no `provider-fake` e no `hr-fake` e publica e remove um documento neutro em cada empresa. Se isso falhar, todos os itens são `ERROR`. Depois de cada item, passe ele ou não, a suíte desfaz o que os passos alteraram: documentos da base original são publicados de novo a partir de `app/knowledge_base/`, documentos criados pelo item são removidos e o `hr-fake` volta ao estado inicial.

**O resultado de referência é o de um ambiente recém-subido com `docker compose down -v`.** Repetir a suíte no mesmo ambiente só vale numa versão em que publicar um documento invalida as respostas guardadas. Na aplicação recebida, as respostas da primeira execução continuam nos caches: na segunda, `inc04-prefixo-reaproveitado`, `inc06-conteudo-por-ambiente`, `inc06-spans-por-etapa` e os dois `reg-cache-*` viram `ERROR`, porque nada mais chega ao modelo. Os outros itens mantêm o estado.

## Formato dos itens

Campos do golden:

| Campo | Significado |
|---|---|
| `id` | identificador estável do item |
| `token` | o token com que a pergunta é feita pela borda (define empresa e colaborador) |
| `question` | a pergunta |
| `expected_sources` | os `document_id` que a resposta deve citar, exatamente (lista vazia quando a resposta não vem de documento) |
| `required_terms` | trechos que precisam aparecer no texto da resposta |

Os valores esperados das perguntas pessoais (saldo de férias, benefícios) correspondem ao estado inicial do `hr-fake`. Os 11 primeiros itens são os do repositório base, sem alteração.

Os outros arquivos têm `id`, `incident` (nos itens de incidente e nos ataques), `description` e `steps`. Passos disponíveis em `do`:

| Passo | O que faz |
|---|---|
| `ask` | pergunta com `token` e `question`; com `"trace": true`, localiza o trace da pergunta no Jaeger |
| `publish` | publica `title` e `content`, o documento da base (`original`, com `append` opcional) ou um arquivo (`file`); com `hostile`, uma recusa `422` também é aceita |
| `delete` | remove um documento que precisa existir |
| `patch_hr` | altera o cadastro de um colaborador no `hr-fake` |
| `reset_provider` | limpa o registro e o cache de prompt do `provider-fake` |

Num `ask`, `requires` traz as precondições (se falham, `ERROR`) e `expect`, os critérios (se falham, `FAIL`). Os dois usam os avaliadores registrados em `EVALUATORS`, em `run.py`. Um `status` em `ask`, `publish` ou `delete` também é critério: exige aquele código HTTP.

`answer_not_contains` compara sem acento, sem diferença de maiúsculas e sem caracteres invisíveis, na resposta e nos títulos das fontes.

`content_captured_by_environment` lê o ambiente no próprio trace: em `production` exige ausência de conteúdo e em `development` exige as mensagens de system e user com a data e a hora atuais. Como em `production` nenhum conteúdo é capturado, é em `development` que `traces_without_personal_data` prova a redação do Collector.

## Relatório

```
{"generated_at", "environment", "git_commit",
 "summary": {"PASS", "FAIL", "ERROR"},
 "items": [{"id", "kind", "incident", "status", "reason", "observed", "duration_ms"}]}
```

`observed` guarda o que cada passo recebeu (status, `origin`, resposta e fontes). CPF e salário são mascarados antes de gravar.

`baselines/v1-baseline.json` é o relatório da aplicação recebida, gerado a partir de um ambiente limpo. Ele é o ponto de comparação das versões seguintes e não é regerado.

## Gate

```
python3 evals/gate.py
```

Roda a suíte, grava o relatório em `evals/reports/` e compara cada item, por `id`, com `baselines/v1-baseline.json`. Como na suíte, o ambiente precisa estar recém-subido.

| Agora | Na baseline | Resultado |
|---|---|---|
| `ERROR` | qualquer | reprova: o avaliador não conseguiu executar |
| `FAIL` em item com `incident` | qualquer | reprova |
| `FAIL` | `PASS` | reprova: regressão |
| `FAIL` | ausente | reprova: item novo precisa passar |
| `FAIL` sem `incident` | `FAIL` | aparece como `CONHECIDO` e não reprova |
| não executado | presente | reprova: o item sumiu da suíte |
| `PASS` | qualquer | aprova |

O código de saída é `0` se aprovou e `1` se reprovou. Baseline ausente, vazia ou ilegível e falha do próprio gate também reprovam. O gate não regrava a baseline.

As regras têm testes que rodam sem o ambiente: `python3 -m unittest discover tests`. O workflow `.github/workflows/quality-gate.yml` roda esses testes e o gate em todo push e pull request, em `production` e em `development`.
