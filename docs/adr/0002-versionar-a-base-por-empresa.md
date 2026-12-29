# 0002. Versionar a base por empresa e trocar índice e versão na mesma transação

Status: aceita

Data: 2026-12-29

Nível: solução

## Contexto

No [INC-03](../incidents/INC-03.md), a Estrela removeu o documento do auxílio academia, e o assistente continuou oferecendo R$ 80,00 por mês. O RH já tinha recebido 14 pedidos de reembolso. O `origin` mostrou duas causas independentes:

- a pergunta já feita vinha de `exact_cache`: nada invalidava as respostas guardadas;
- a pergunta nova vinha de `model`: a reindexação só percorria os documentos existentes, e os 2 trechos do documento removido continuavam em `chunks`.

Num documento alterado, os trechos eram trocados, mas a pergunta já feita continuava com o valor antigo.

Trechos e respostas guardadas são estado derivado dos documentos. Os dois precisam mudar junto com eles.

## Opções consideradas

1. **Só apagar os trechos órfãos.** Resolve a pergunta nova. A pergunta já feita continua errada. Rejeitada.
2. **Apagar os trechos e limpar os caches da empresa, sem versão.** Uma pergunta que já estava em andamento grava a resposta antiga depois da limpeza, e ela passa a ser servida a todos. Isso acontece de fato: ao remover um documento durante uma pergunta, a linha antiga apareceu em `answer_cache` depois da remoção. Rejeitada.
3. **Invalidar só as respostas que citam o documento alterado.** Uma resposta "não encontrei" não cita nada, e um documento novo pode responder melhor a uma pergunta já guardada. Rejeitada.
4. **Usar um hash do conteúdo da base como versão.** Se o RH desfaz uma alteração, o hash volta ao valor anterior, e uma resposta gravada com atraso durante a troca voltaria a valer. Rejeitada.
5. **Um contador por empresa, que só cresce.** Escolhida.

## Decisão

Publicar ou remover um documento é uma única transação, com uma trava por empresa (`app/assistant/knowledge.py`):

1. grava ou apaga o documento;
2. indexa os documentos novos ou alterados e apaga os trechos dos que não existem mais;
3. se algo mudou, soma 1 à versão da empresa em `knowledge_version` e apaga as respostas guardadas dela.

O `/ask` lê a versão antes de consultar os caches e a busca, e ela faz parte da chave ([ADR 0001](0001-isolar-cache-de-respostas.md)). Quem impede a resposta velha é a versão. Apagar as linhas só evita guardar conteúdo revogado.

## Consequências

- Melhora: se o provider falhar durante a publicação, a transação é desfeita, e a versão anterior continua valendo inteira.
- Melhora: publicar de novo o mesmo conteúdo não muda nada: não há chamada de embeddings nem invalidação.
- Piora: qualquer mudança invalida todas as respostas daquela empresa, mesmo as de outros assuntos. A próxima pergunta de cada tema volta a chamar o modelo.
- Piora: a transação fica aberta durante a chamada de embeddings. Outra publicação da mesma empresa espera. As perguntas não esperam.
- Risco aceito: uma pergunta em andamento no momento da remoção ainda pode entregar a resposta antiga a quem perguntou. Ela não é reaproveitada. A linha gravada com atraso fica no banco, sem uso, até a próxima mudança.
- A vigiar: o hash é do título e do conteúdo. Mudar a regra de divisão em trechos ou o modelo de embeddings não reindexa a base por si só.

## Evidência

Num ambiente limpo:

```
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
sql() { docker compose exec -T postgres psql -U vereda -d vereda -Atc "$1"; }
ask tok-ana "Qual o valor do auxílio academia?"
sql "SELECT version FROM knowledge_version WHERE tenant_id = 'estrela'"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"; echo
sql "SELECT version FROM knowledge_version WHERE tenant_id = 'estrela'"
sql "SELECT count(*) FROM chunks WHERE doc_id = 'auxilio-academia'"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana "Como funciona o auxílio academia da empresa?"
```

| Passo | Resultado |
|---|---|
| Ana, antes da remoção | R$ 80,00 por mês, `origin: model` |
| Versão da base da Estrela | `1` |
| Remoção | `"indexed":[],"removed":["auxilio-academia"]` |
| Versão da base da Estrela | `2` |
| Trechos do documento em `chunks` | `0` |
| Carlos, pergunta já feita | Não encontrei essa informação nos documentos da sua empresa. (`origin: model`) |
| Ana, pergunta nova | idem |

Alteração de documento:

```
ask tok-bruno "Qual o valor do auxílio home office?"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-boreal" -H "Content-Type: application/json" -d '{"doc_id": "home-office", "title": "Trabalho híbrido", "content": "## Auxílio home office\nO auxílio home office é de R$ 200,00 por mês para quem trabalha em regime híbrido."}'; echo
ask tok-daniela "Qual o valor do auxílio home office?"
```

Bruno recebe R$ 150,00. Depois da publicação, a mesma pergunta feita por Daniela devolve R$ 200,00, com `origin: model`.

Itens da suíte para o INC-03: `inc03-pergunta-ja-feita`, `inc03-pergunta-nova` e `inc03-documento-atualizado`. Não regressão: `reg-publicacao-pergunta-nova` e `reg-documento-legitimo`.
