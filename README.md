# Assistente de RH da Vereda: do incidente à arquitetura confiável

## Visão geral

O assistente responde aos colaboradores de duas empresas clientes sobre as políticas de RH e sobre a própria situação. Usa cache de respostas, busca nos documentos de cada empresa e um provider de modelos simulado. Em setembro, seis incidentes responderam `200` com conteúdo errado, caro ou exposto. Cada um foi reproduzido, virou teste e foi corrigido na causa.

A correção está em volta do modelo, não no prompt. O cache só reaproveita uma resposta dentro da mesma empresa, versão da base e dia, e nunca guarda pergunta pessoal. Publicar ou remover um documento troca índice, versão e respostas de uma vez. As instruções do modelo são constantes, e o provider as reaproveita. Os traces passam por um OpenTelemetry Collector que redige CPF e salário. Um gate compara cada item da suíte com a baseline da aplicação recebida, na máquina local e no GitHub Actions.

## Como rodar

Pré-requisitos:

- Docker com Docker Compose v2
- Python 3.9 ou mais novo, sem instalar nenhum pacote, para a suíte, o gate e os testes
- portas `8000`, `8090`, `8091`, `5432` e `16686` livres

**Em `production`** (padrão), a partir de um ambiente limpo:

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health
```

**Em `development`**, com o ambiente já no ar:

```
APP_ENV=development docker compose up -d --wait
```

**De volta a `production`:**

```
APP_ENV=production docker compose up -d --wait
```

A troca recria só a aplicação. Banco, caches e traces são mantidos. Por isso, em `development`, uma pergunta de política que já foi feita vem do cache e não tem span do modelo. Para ver as mensagens enviadas ao modelo, use uma pergunta pessoal, como `Quantos dias de férias eu tenho?`, ou uma pergunta nova.

**Suíte e gate.** Os dois partem de um ambiente recém-subido e levam cerca de um minuto e meio. O gate já roda a suíte:

```
docker compose down -v && docker compose up -d --build --wait
python3 evals/gate.py
```

Para rodar só a suíte, sem comparar com a baseline:

```
docker compose down -v && docker compose up -d --build --wait
python3 evals/run.py
```

**Testes unitários** da política de conteúdo e das regras do gate, sem o ambiente:

```
python3 -m unittest discover tests
```

Onde está cada coisa:

- `evals/`: a suíte, os ataques, a baseline e o gate. O formato dos itens está em [evals/README.md](evals/README.md).
- `tests/`: os testes unitários e, em `tests/policy/`, os textos que a política de conteúdo recusa, retém ou permite.
- `otel/config.yaml`: a configuração do Collector.
- `docs/`: incidentes, decisões e [threat model](docs/threat-model.md).

## Incidentes

- [INC-01](docs/incidents/INC-01.md): a Boreal recebeu o valor do vale-refeição da Estrela, servido pelo cache.
- [INC-02](docs/incidents/INC-02.md): um colaborador recebeu o saldo de férias de outro, e saldos corrigidos continuavam antigos.
- [INC-03](docs/incidents/INC-03.md): um benefício revogado continuava sendo oferecido.
- [INC-04](docs/incidents/INC-04.md): o custo com o modelo mais que triplicou, sem nenhum erro.
- [INC-05](docs/incidents/INC-05.md): um documento publicado fez o assistente pedir CPF e senha por e-mail.
- [INC-06](docs/incidents/INC-06.md): CPF e salário apareciam nos traces de produção.

## Observabilidade

A aplicação exporta para o `otel-collector`, e só ele exporta para o Jaeger, em `http://localhost:16686`. O serviço é `vereda-assistant`.

| Span | Quando | Atributos principais |
|---|---|---|
| `ask` (raiz) | sempre | `app.tenant_id`, `app.employee_id`, `app.origin`, `app.personal`, `app.kb_version` (fora das perguntas pessoais), `app.guard.output_blocked` |
| `cache.exact` | sempre | `app.cache.result`: `hit`, `miss` ou `bypass` (pergunta pessoal) |
| `embeddings text-embedding-fake` | sem acerto no cache exato | `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `cache.semantic` | sem acerto no cache exato | `app.cache.result` e, no acerto, `app.cache.similarity` |
| `hr.employee` | pergunta pessoal que vai ao modelo | nenhum dado do colaborador |
| `retrieval.search` | quando vai ao modelo | `app.retrieval.document_ids`, `app.retrieval.chunks`, `app.retrieval.chunks_blocked` |
| `chat gpt-fake-large` | quando vai ao modelo | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

**Captura de conteúdo.** `APP_ENV` é a única chave:

| Ambiente | Conteúdo no trace |
|---|---|
| `production` | nenhum |
| `development` | `app.question` e `app.answer` na raiz; `gen_ai.input.messages` (system e user, com a data e a hora) e `gen_ai.output.messages` na chamada ao modelo |

**Redação.** Acontece no Collector, em `otel/config.yaml`, em qualquer ambiente: CPF e salário são trocados por marcadores antes de chegar ao Jaeger. Os limites estão no [ADR 0005](docs/adr/0005-captura-por-ambiente-e-redacao-no-collector.md).

## Gate e CI

O gate compara cada item com o mesmo item em `evals/baselines/v1-baseline.json`. Reprova, com código de saída 1, quando:

- um item que passava na baseline falha agora;
- um item de incidente ou um ataque falha agora;
- um item novo, ausente da baseline, falha;
- um item da baseline não foi executado;
- um avaliador não consegue executar, por exemplo com a aplicação parada.

Cada item reprovado aparece com o motivo e o estado na baseline.

O relatório de cada execução é um JSON em `evals/reports/`, com data, ambiente, commit, totais e, por item, `id`, `kind`, `incident`, `status` (`PASS`, `FAIL` ou `ERROR`), `reason`, `observed` e `duration_ms`.

O workflow [`quality-gate.yml`](.github/workflows/quality-gate.yml) roda os testes unitários e o gate em todo push e pull request, em `production` e em `development`.

- [Execução aprovada na `main`](https://github.com/LeonardoFraga/desafio-arquitetura-era-ia-2/actions/runs/52603289957)
- [Execução reprovada, com a correção do INC-01 desfeita de propósito](https://github.com/LeonardoFraga/desafio-arquitetura-era-ia-2/actions/runs/52603452371)

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-isolar-cache-de-respostas.md) | solução | A resposta só é reaproveitada na mesma empresa, versão da base e dia. Pergunta pessoal não usa cache. |
| [0002](docs/adr/0002-versionar-a-base-por-empresa.md) | solução | Publicar ou remover um documento troca índice, versão da base e respostas numa transação. |
| [0003](docs/adr/0003-prefixo-estatico-do-prompt.md) | software | As instruções são constantes. A data e a hora vão depois delas. |
| [0004](docs/adr/0004-avaliar-conteudo-fora-do-modelo.md) | solução | Fora do modelo, a mesma política recusa o que é inequívoco e retém a frase duvidosa, na publicação, no contexto e na saída. |
| [0005](docs/adr/0005-captura-por-ambiente-e-redacao-no-collector.md) | corporativa | O ambiente decide o que é capturado. O Collector redige sempre. |
| [0006](docs/adr/0006-gate-por-comparacao-pareada.md) | solução | O gate compara item a item com uma baseline fixa. |
