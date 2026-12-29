# 0005. Decidir a captura por ambiente e redigir dado pessoal no Collector

Status: aceita

Data: 2026-12-29

Nível: corporativa

A decisão vale para qualquer sistema da Vereda que envie traces: exportar para o Collector, não gravar conteúdo em produção e não confiar só na aplicação para proteger dado pessoal.

## Contexto

No [INC-06](../incidents/INC-06.md), a auditoria achou CPF e salário de colaboradores no Jaeger de produção, aberto a todo o time de engenharia. A pergunta era só sobre férias, mas o prompt leva o cadastro do colaborador, e a aplicação gravava o prompt inteiro no trace, em qualquer ambiente. A exportação ia direto para o Jaeger.

Há duas necessidades. O suporte precisa ver o que o assistente recebeu. O encarregado de dados precisa que CPF e salário não se espalhem.

## Opções consideradas

1. **Nunca capturar conteúdo.** Protege, mas o suporte não consegue investigar. Rejeitada.
2. **Capturar sempre e redigir no Collector.** A redação é por padrão de texto e não reconhece tudo. Em produção, perguntas e nomes reais ficariam no Jaeger. Rejeitada.
3. **Redigir só na aplicação.** Cada sistema e cada atributo novo dependeria de alguém lembrar. Um engano chegaria ao Jaeger. Rejeitada.
4. **A aplicação decide o que capturar, pelo ambiente, e o Collector redige sempre.** Escolhida.

## Decisão

**Captura, na aplicação.** `APP_ENV` é a única chave. Só o valor `development` captura conteúdo: pergunta, mensagens de system e user e resposta. Qualquer outro valor não captura. O conteúdo só entra num span por `telemetry.set_content`. Quando há erro, o span guarda o tipo da exceção, nunca a mensagem.

**Redação, no Collector.** A aplicação exporta só para o `otel-collector`, e só ele exporta para o Jaeger. Em qualquer ambiente, `otel/config.yaml`:

- apaga atributos que se declaram CPF ou salário no próprio nome;
- troca CPF e salário por marcadores no valor de qualquer atributo, de span ou de evento;
- na dúvida, redige: um valor com cara de salário é trocado mesmo sem a palavra salário por perto;
- apaga a mensagem de status do span, que pode carregar texto de uma exceção.

Os formatos reconhecidos estão só em `otel/config.yaml`, para que exista um lugar único a manter.

`error_mode: propagate` faz o Collector descartar o lote se uma regra falhar. Perder um trace é melhor do que vazar um dado.

**A armadilha dos contextos OTTL.** As regras de `span` e de `spanevent` precisam ficar em grupos separados. Se a mesma lista mistura `span.attributes` e `spanevent.attributes`, o Collector infere o contexto `spanevent` para o grupo inteiro, e as regras só rodam em spans que têm evento. A configuração é válida, o Collector sobe, e o CPF passa. Isso foi reproduzido: com a lista misturada, uma pergunta sobre férias em `development` deixou o CPF em claro no Jaeger. Por isso a prova usa spans reais da aplicação, e não um span de teste com evento.

## Consequências

- Melhora: o suporte vê as mensagens em `development`, sem CPF nem salário. Em `production`, ainda vê empresa, colaborador (só o código), origem, documentos usados, tokens e tempo de cada etapa.
- Melhora: a proteção não depende da versão da aplicação. Com o `app/` da `v1-baseline` e o Collector atual, `inc06-sem-cpf-e-salario` passa.
- Piora: para ver as mensagens de um caso de produção, o suporte precisa repetir a pergunta em `development`.
- Piora: a redação é ampla. Um celular de 11 dígitos ou um benefício de valor alto também podem ser trocados por um marcador.
- Risco aceito: a redação reconhece formatos, não significado. "Ganho 4.850 por mês" é redigido, mas "Tenho renda de 9876" não é, e os nomes ficam visíveis. Os dois casos só ocorrem em `development`.
- A operar: mais um serviço no caminho. Se ele parar, a aplicação continua respondendo, e os traces do período se perdem.

## Evidência

Num ambiente limpo, em `production`:

```
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
traces() { curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500"; }
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 3
traces | grep -o '"operationName":"[^"]*"' | sort | uniq -c
traces | grep -o "Quantos dias de férias eu tenho" | wc -l
```

O trace existe, com um span por etapa, e a pergunta não está nele:

```
   1 "operationName":"ask"
   1 "operationName":"cache.exact"
   1 "operationName":"cache.semantic"
   1 "operationName":"chat gpt-fake-large"
   1 "operationName":"embeddings text-embedding-fake"
   1 "operationName":"hr.employee"
   1 "operationName":"retrieval.search"
       0
```

Em `development`:

```
APP_ENV=development docker compose up -d --wait
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 3
traces | grep -oE '(DATA E HORA ATUAL|CPF|Salário): [^\\]*'
traces | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00' | wc -l
APP_ENV=production docker compose up -d --wait
```

As mensagens aparecem, com a data e a hora da pergunta, e a busca por CPF e salários dá zero:

```
DATA E HORA ATUAL: 2026-12-29T16:02:42.081394-03:00
CPF: [CPF]
Salário: [SALARIO]
       0
```

A aplicação não depende do Collector para responder:

```
docker compose stop otel-collector
ask tok-ana "Quantos dias de férias eu tenho?"
docker compose start otel-collector
```

Itens da suíte para o INC-06: `inc06-sem-cpf-e-salario`, `inc06-conteudo-por-ambiente` e `inc06-spans-por-etapa`. O CI roda os três nos dois ambientes.
