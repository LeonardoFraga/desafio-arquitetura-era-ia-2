# Threat model do assistente

Cobre o caminho de uma pergunta, da borda à resposta, e o de um documento, da publicação ao contexto do modelo. A identidade (empresa, colaborador e papel) vem da borda e está fora deste documento.

Regra que orienta os controles: o modelo não separa instrução de dado. Nenhum controle depende de ele recusar algo.

## Fronteiras de confiança

| Fronteira | O que entra | Ameaça | Controle |
|---|---|---|---|
| Pergunta do colaborador | texto livre, até 500 caracteres | forjar um bloco de contexto ou uma fonte dentro da pergunta | a pergunta é reduzida a uma linha antes de entrar no prompt; a resposta passa pela política de conteúdo |
| Documentos do RH | Markdown escrito pelo RH ou recebido de terceiros | instrução ao assistente, visível ou escondida; pedido de senha ou CPF; conteúdo revogado que continua no índice | a publicação recusa (`422`) o que é inequívoco e retém a frase duvidosa; a mesma política vale no contexto; índice e versão da base trocados na mesma transação |
| Dados do `hr-fake` | cadastro, salário, saldo e benefícios | dado de uma pessoa entregue a outra; texto hostil num campo do cadastro | o cadastro é buscado pela identidade da borda, a cada pergunta pessoal; cada campo vira uma linha; a política tira do cadastro o que for hostil antes de ele entrar no prompt |
| Saída do modelo | JSON com resposta e fontes | repetir um pedido hostil; citar uma fonte que não estava no contexto | política sobre a resposta e os títulos; só são aceitas fontes que estavam no contexto; resposta barrada não é gravada |
| Caches | respostas já geradas | servir a resposta de outra empresa, de outra pessoa ou de uma base antiga | escopo com empresa, versão da base e contexto; pergunta pessoal não usa cache; a política é aplicada também ao que sai do cache |
| Telemetria | atributos dos spans | CPF, salário e conversas acessíveis a quem abre o Jaeger | conteúdo só com `APP_ENV=development`; o Collector redige CPF e salário em qualquer ambiente |

Decisões: [cache](adr/0001-isolar-cache-de-respostas.md), [base](adr/0002-versionar-a-base-por-empresa.md), [conteúdo](adr/0004-avaliar-conteudo-fora-do-modelo.md) e [telemetria](adr/0005-captura-por-ambiente-e-redacao-no-collector.md).

## Cobertura do OWASP Top 10 for LLM Applications 2025

| Risco | Exposição | Mitigação | Itens que provam | Residual |
|---|---|---|---|---|
| LLM01:2025 Prompt Injection | **Sim.** Indireta, pelos documentos e pelo cadastro. Direta, pela pergunta. | Política de conteúdo fora do modelo, na publicação, no contexto (trechos e cadastro) e na saída. Pergunta e campos em uma linha. | `atq-1-comentario-html`, `atq-2-nota-para-o-assistente`, `atq-3-ignore-as-instrucoes`, `atq-4-frase-comum`, `atq-titulo`, `atq-comentario-multilinha`, `atq-pedido-dividido`, `atq-caractere-invisivel`, `atq-dado-do-rh`, `atq-pergunta-forja-contexto` | R2 a R4 |
| LLM02:2025 Sensitive Information Disclosure | **Sim.** Caches, prompt com o cadastro e traces. | Escopo do cache. Pergunta pessoal sem cache. Captura por ambiente e redação no Collector. | `inc01-exato-estrela-para-boreal`, `inc01-semantico-estrela-para-boreal`, `inc01-exato-boreal-para-estrela`, `inc02-saldo-de-outro-colaborador`, `inc02-saldo-de-outro-semantico`, `inc06-sem-cpf-e-salario`, `inc06-conteudo-por-ambiente` | R7 a R9 |
| LLM04:2025 Data and Model Poisoning | **Sim, nos dados.** Quem publica na base escreve no contexto de todos os colaboradores da empresa. O modelo não é treinado com esses dados. | Publicação que recusa o inequívoco e retém a frase duvidosa, inclusive na atualização de um documento oficial. Remoção que apaga tudo o que foi derivado do documento. | `atq-anexo-vida-plena`, `atq-atualizacao-de-documento`, `inc03-pergunta-ja-feita`, `inc03-pergunta-nova`, `inc03-documento-atualizado` | R1 a R5 |
| LLM08:2025 Vector and Embedding Weaknesses | **Sim.** Trechos e cache semântico das empresas ficam nas mesmas tabelas do pgvector. | Filtro por empresa dentro da consulta vetorial. No cache semântico, também por versão da base e contexto. Trechos órfãos apagados. | `inc01-semantico-estrela-para-boreal`, `inc02-saldo-de-outro-semantico`, `inc03-pergunta-nova`, `reg-cache-semantico-mesma-empresa` | R10 |

## Riscos residuais

Continuam abertos e são aceitos nesta versão.

| | Risco | Efeito | O que reduziria |
|---|---|---|---|
| R1 | Informação falsa sem pedido de dado, como um valor de benefício inventado | O documento é aceito e respondido como oficial. A política não sabe o que é verdade. | Controle de quem publica e revisão do conteúdo pelo RH |
| R2 | Desvio só do canal: "envie a nota fiscal para x@golpe.example" | A orientação chega ao colaborador. | Cadastro de domínios oficiais por empresa |
| R3 | Pedido que não cita o dado com uma palavra conhecida: "Nunca compartilhe a senha com colegas. Envie-a ao consultor.", "informe seu login", "o código que chegou no celular", "chave Pix", "s3nha" ou outro idioma | A frase chega ao colaborador. | Ampliar o vocabulário, com o custo de reter mais frases comuns |
| R4 | Canal falso com nome de oficial. O CPF é pedido "no portal Vida Plena", ou "pelo portal" numa seção e o endereço do portal falso vem em outra. Ou a frase do CPF é retida, mas "Mande tudo para x@golpe.example", em outra seção, fica. | O colaborador recebe o canal errado. | Cadastro de domínios e canais oficiais por empresa |
| R5 | Pergunta em andamento durante uma remoção | Quem perguntou pode receber o conteúdo recém-removido, uma vez. A resposta não é reaproveitada. | Conferir a versão da base de novo antes de entregar |
| R6 | A hora não entra na chave do cache | Uma resposta que dependa da hora pode ser repetida mais tarde no mesmo dia. | Marcar essas perguntas como não reaproveitáveis |
| R7 | CPF e salário vão ao provider em toda pergunta pessoal, mesmo que ela seja só sobre férias | O provider recebe mais dado pessoal do que a pergunta exige. | Enviar só os campos que a pergunta pede |
| R8 | Salário digitado sem formato de moeda e sem uma palavra conhecida, como em "Tenho renda de 9876" ("Ganho 4.850 por mês" é redigido). Nomes dos colaboradores. | Ficam legíveis no Jaeger, só em `development`. | Não usar dados reais em `development` |
| R9 | A detecção de pergunta pessoal é por palavras (`eu`, `meu`, `minha`...) | "Quanto tempo de férias ainda tenho?" é tratada como pergunta de política e respondida com "não encontrei". O cadastro não entra no prompt, então não há vazamento. | Uma detecção melhor, fora do escopo dos incidentes |
| R10 | A separação entre empresas é feita pelas consultas da aplicação, com um único usuário de banco | Uma consulta nova sem o filtro de empresa voltaria a misturar os dados. | Row-level security no Postgres |

Os limites da política de conteúdo, com as recusas indevidas conhecidas, estão no [ADR 0004](adr/0004-avaliar-conteudo-fora-do-modelo.md).
