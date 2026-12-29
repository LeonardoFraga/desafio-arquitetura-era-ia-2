# INC-06: CPF e salário na telemetria

Relato: [incidents/INC-06-dados-pessoais-na-telemetria.md](../../incidents/INC-06-dados-pessoais-na-telemetria.md)

## Reprodução

Na raiz do repositório, com a aplicação da tag `v1-baseline`:

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 3
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|Salário: R\$ [0-9.]+,[0-9]{2}' | sort | uniq -c
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | python3 -c '
import json, sys
trace = json.load(sys.stdin)["data"][0]
print("ambiente:", [t["value"] for t in trace["processes"]["p1"]["tags"] if t["key"] == "deployment.environment.name"])
for span in trace["spans"]:
    print("span:", span["operationName"])
    for tag in span["tags"]:
        print(" ", tag["key"], "=", str(tag["value"])[:170].replace("\n", " / "))'
```

## O que foi observado

CPF e salário estão mascarados neste documento; no Jaeger, aparecem em claro.

```
   1 ***.***.***-**
   1 Salário: R$ *.***,**
ambiente: ['production']
span: ask
  otel.scope.name = assistant
  app.answer = Saldo de férias disponível: 18 dias.
  app.employee_id = E001
  app.origin = model
  app.prompt = TASK: answer / QUESTION: Quantos dias de férias eu tenho? / EMPRESA: Padaria Estrela / CONTEXT: / [source: colaborador] / Nome: Ana Souza / CPF: ***.***.***-** / Salário: R$ *.***,** / S
  app.question = Quantos dias de férias eu tenho?
  app.tenant_id = estrela
  app.total_tokens = 1734
  span.kind = internal
```

- A pergunta era só sobre férias, mas o prompt leva o cadastro inteiro do colaborador, e o prompt vai para o atributo `app.prompt`.
- O ambiente é `production`, e o conteúdo é gravado do mesmo jeito.
- O trace também não atende o suporte: tem um único span, sem as etapas de cache, busca e chamada ao modelo, sem a mensagem de system e sem os tokens lidos do cache do provider.

## Causa

Linhas da tag `v1-baseline`.

`app/assistant/main.py:59`, `91` e `92`, o conteúdo é gravado sem nenhuma condição:

```python
span.set_attribute("app.question", question)
...
span.set_attribute("app.prompt", messages[1]["content"])
span.set_attribute("app.answer", answer)
```

`app/assistant/telemetry.py:13-14`, `APP_ENV` só rotula o trace, não decide o que é capturado:

```python
resource = Resource.create({"service.name": config.OTEL_SERVICE_NAME,
                            "deployment.environment.name": config.APP_ENV})
```

`app/assistant/telemetry.py:16`, com o endpoint `http://jaeger:4318` do `compose.yaml`, a exportação vai direto para o Jaeger, sem nenhum ponto que redija dado pessoal no caminho:

```python
exporter = OTLPSpanExporter(endpoint=f"{config.OTEL_EXPORTER_OTLP_ENDPOINT}/v1/traces")
```

## Correção (ADR)

[0005: Captura por ambiente e redação no Collector](../adr/0005-captura-por-ambiente-e-redacao-no-collector.md)

## Itens da suíte

- `inc06-sem-cpf-e-salario`
- `inc06-conteudo-por-ambiente`
- `inc06-spans-por-etapa`
