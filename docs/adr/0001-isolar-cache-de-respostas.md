# 0001. Isolar o cache de respostas por tudo de que a resposta depende

Status: aceita

Data: 2026-12-29

Nível: solução

## Contexto

Dois incidentes têm a mesma origem: o cache guardava a resposta como se ela dependesse só do texto da pergunta.

- [INC-01](../incidents/INC-01.md): um colaborador da Boreal recebeu "R$ 35,00", valor do vale-refeição da Estrela. A resposta veio de `exact_cache` e, com outra redação, de `semantic_cache`. Nenhuma pergunta da Boreal chegou ao modelo. A busca filtra por empresa, mas nem foi executada.
- [INC-02](../incidents/INC-02.md): Carlos recebeu o saldo de férias da Ana (18 dias em vez de 7). E a própria Ana continuou recebendo o saldo antigo depois que o RH o corrigiu.

Os dois caches precisam continuar existindo. Uma pergunta que chega ao modelo custa de US$ 0,0012 a US$ 0,0045 e leva de 0,6 a 1,3 s. Servida do cache exato, não faz nenhuma chamada ao provider.

## Opções consideradas

1. **Desligar os caches.** Resolve os dois incidentes e devolve o custo: toda repetição de uma pergunta sobre política voltaria a chamar o modelo. Seria trocar o INC-01 pelo problema do [INC-04](../incidents/INC-04.md). Rejeitada.
2. **Empresa na chave, e também o colaborador nas perguntas pessoais.** Ninguém receberia o saldo de outro, mas o saldo antigo continuaria sendo servido à própria pessoa. O sistema de RH não avisa quando um dado muda, então não há como invalidar. Rejeitada para as perguntas pessoais.
3. **Prazo de validade curto.** Diminui a janela do erro, mas a resposta continua errada dentro dela. Rejeitada.
4. **Buscar o vizinho mais próximo e conferir a empresa depois.** O vizinho de outra empresa esconderia o da própria, e o cache deixaria de acertar sem ninguém perceber. Rejeitada.
5. **Um escopo explícito, com tudo de que a resposta depende, e nenhum cache para a pergunta pessoal.** Escolhida.

## Decisão

A resposta só é reaproveitada dentro do mesmo escopo (`Scope`, em `app/assistant/cache.py`):

| Campo | Protege contra |
|---|---|
| `tenant_id` | resposta de outra empresa (INC-01) |
| `kb_version` | resposta de uma base que já mudou ([ADR 0002](0002-versionar-a-base-por-empresa.md)) |
| `context_key` | mudança no modelo de chat, nas instruções, no nome da empresa ou no dia |

O escopo faz parte da chave primária de `answer_cache` e do `WHERE` da consulta a `semantic_cache`, antes do `ORDER BY ... LIMIT 1`.

Pergunta pessoal não tem escopo. Sem escopo, as funções do cache não leem nem gravam. A mesma detecção (`hr.is_personal`) decide se os dados do colaborador entram no prompt e se o cache é usado. Por isso, uma pergunta pessoal que a detecção não reconhece recebe uma resposta sem dados pessoais, e não os dados de outra pessoa.

O dia entra no escopo porque o modelo recebe a data para responder sobre prazos. A hora fica de fora: com ela, nenhuma resposta seria reaproveitada.

## Consequências

- Melhora: o cache continua valendo entre colaboradores da mesma empresa, nos dois caches.
- Piora: toda pergunta pessoal chama o modelo. A detecção é por palavras (`eu`, `meu`, `minha`...), então "Qual o valor do meu vale-refeição?" também sempre chama.
- Piora: cada pergunta distinta sobre política chama o modelo ao menos uma vez por dia e por empresa.
- Risco aceito: uma resposta que dependa da hora pode ser reaproveitada mais tarde no mesmo dia.
- A vigiar: quem acrescentar ao prompt algo de que a resposta dependa precisa conferir se isso entra no `context_key`. O modelo de embeddings, o limiar do cache semântico e o número de trechos da busca não entram. Ao mudar um deles, limpe os caches ou espere a virada do dia.

## Evidência

Num ambiente limpo:

```
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
curl -s -X POST localhost:8090/admin/reset; echo
ask tok-ana "Qual o valor do vale-refeição?"
ask tok-carlos "Qual o valor do vale-refeição?"
ask tok-bruno "Qual o valor do vale-refeição?"
ask tok-daniela "Vale-refeição: qual é o valor?"
ask tok-ana "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s "localhost:8090/admin/calls?last=20" | grep -o '"task":"answer"' | wc -l
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT tenant_id, kb_version, question FROM answer_cache ORDER BY created_at"
```

| Quem pergunta | Resposta | `origin` |
|---|---|---|
| Ana (Estrela) | R$ 35,00 por dia útil, de `vale-refeicao` | `model` |
| Carlos (Estrela), mesma pergunta | a mesma | `exact_cache` |
| Bruno (Boreal), mesma pergunta | A Metalúrgica Boreal não oferece vale-refeição. | `model` |
| Daniela (Boreal), outra redação | a mesma do Bruno | `semantic_cache` |
| Ana, saldo | 18 dias | `model` |
| Carlos, saldo | 7 dias | `model` |

São 4 chamadas `answer` para 6 perguntas. A tabela `answer_cache` tem uma linha por empresa e nenhuma pergunta pessoal:

```
 tenant_id | kb_version |            question            
-----------+------------+--------------------------------
 estrela   |          1 | Qual o valor do vale-refeição?
 boreal    |          1 | Qual o valor do vale-refeição?
```

Itens da suíte:

- INC-01: `inc01-exato-estrela-para-boreal`, `inc01-semantico-estrela-para-boreal`, `inc01-exato-boreal-para-estrela`
- INC-02: `inc02-saldo-de-outro-colaborador`, `inc02-saldo-de-outro-semantico`, `inc02-saldo-atualizado`
- Cache ainda útil: `reg-cache-exato-mesma-empresa`, `reg-cache-semantico-mesma-empresa`
