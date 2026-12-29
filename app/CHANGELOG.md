# Changelog do assistente

## 2026-12-29
- Traces passam pelo OpenTelemetry Collector, com um span por etapa do `/ask`. A pergunta, as mensagens e a resposta só são capturadas com `APP_ENV=development`, e o Collector redige CPF e salário em qualquer ambiente (INC-06). Substitui a captura de 2026-05-15.
- Os caches de respostas passam a separar empresa, versão da base e dia. Pergunta sobre a situação do próprio colaborador não é lida do cache nem gravada nele (INC-01 e INC-02).
- A data e a hora atuais continuam em toda chamada ao modelo, agora depois das instruções, que voltam a ser idênticas entre chamadas e reaproveitadas pelo cache de prompt do provider (INC-04).
- Publicar ou remover um documento troca trechos, versão da base e respostas guardadas numa única transação. A resposta da publicação e da remoção ganha a lista `removed` (INC-03).
- Documento que dá ordens ao assistente, ou que junta dado sensível (senha, CPF, dados bancários) e endereço na mesma frase, é recusado com `422` e o motivo. Nos demais, a frase com dado sensível só é indexada se tiver uma das formas permitidas, e endereços saem das seções que falam desse dado, ou do documento inteiro se alguma dessas frases foi retida; a resposta da publicação lista o que ficou de fora em `withheld`. A mesma política vale para o contexto enviado ao modelo e para toda resposta entregue. Comentários HTML e caracteres invisíveis não são mais indexados (INC-05).
- O schema mudou: suba com o volume limpo (`docker compose down -v`).

## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.

## 2026-07-20
- Cache semântico de respostas no pgvector: perguntas parecidas reaproveitam uma resposta já gerada (similaridade mínima de 0,92). Objetivo: reduzir custo e tempo de resposta.

## 2026-07-01
- Cache exato de respostas: a mesma pergunta não chama o modelo de novo.

## 2026-06-10
- O RH de cada empresa publica e revoga documentos pelo painel (`/admin/documents`), com reindexação automática.

## 2026-05-15
- Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte.

## 2026-05-02
- Lançamento do assistente para as duas primeiras empresas clientes: Padaria Estrela e Metalúrgica Boreal.
