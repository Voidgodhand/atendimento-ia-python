# 01 — Especificação do atendente educacional com RAG

## Objetivo

Construir uma API REST em Python que receba a pergunta e o nome do cliente, mantenha em MongoDB o contexto recente de cada usuário e responda em português com apoio de uma base de conhecimento. A API de atendimento gera o embedding da pergunta com a OpenAI, consulta uma API de conhecimento por MCP e usa os trechos encontrados para orientar a resposta. MongoDB, a base vetorial PostgreSQL com pgvector e os serviços são executados localmente com Docker.

## Escopo

- API de atendimento com continuidade de conversa e identificação do cliente pelo nome.
- Persistência das interações de atendimento em MongoDB e recuperação das cinco interações anteriores do mesmo nome.
- Geração de embeddings da pergunta e geração da resposta usando a OpenAI.
- API de conhecimento separada, com uma ferramenta MCP para busca semântica.
- PostgreSQL com pgvector, executado localmente em Docker, para persistir trechos e embeddings.
- Recuperação dos até três trechos mais semelhantes para enriquecer o prompt do atendente.
- O atendimento sempre usa OpenAI, embeddings e recuperação MCP/pgvector; em testes, os provedores são substituídos para evitar chamadas externas.
- Swagger UI, OpenAPI, testes sem dependência de rede e instruções para execução local.

O nome identifica a memória do usuário e pode ser usado para personalizar o atendimento; não é mecanismo de autenticação ou autorização e nomes iguais compartilham o mesmo histórico. Para a memória, o nome é normalizado removendo espaços das extremidades e comparado de forma exata, respeitando maiúsculas e minúsculas. O nome não deve ser incluído no texto usado para gerar o embedding. As interações são persistidas no MongoDB; os trechos de conhecimento são persistidos no PostgreSQL/pgvector.

## Fluxo funcional

1. O cliente envia `nome`, `mensagem` e, para continuar uma conversa, o `conversa_id` recebido anteriormente.
2. A API de atendimento valida os dados e consulta no MongoDB as cinco interações mais recentes associadas ao nome normalizado, independentemente do `conversa_id`. As interações recuperadas são ordenadas cronologicamente para compor o contexto.
3. A API envia somente a pergunta à API de embeddings da OpenAI. O modelo e a dimensão resultante precisam ser compatíveis com os embeddings armazenados.
4. A API de atendimento chama a ferramenta MCP da API de conhecimento, enviando o vetor da pergunta e solicitando no máximo três resultados.
5. A API de conhecimento consulta o PostgreSQL/pgvector e devolve os trechos mais semelhantes em ordem decrescente de similaridade.
6. A API de atendimento monta o contexto com as instruções do atendente, as interações anteriores, os trechos recuperados e a pergunta atual. Em seguida, solicita a resposta à OpenAI.
7. Após gerar uma resposta válida, a API persiste no MongoDB a interação completa (nome normalizado, `conversa_id`, pergunta, resposta e data/hora) e então devolve a resposta ao cliente. Uma falha em qualquer dependência necessária ao fluxo não deve gravar uma interação incompleta.

Se a base tiver menos de três trechos, a busca pode retornar menos resultados. Se nenhum trecho for encontrado ou o material recuperado não responder à pergunta, o atendente deve informar que não encontrou informação suficiente na base e não inventar fatos. A indisponibilidade da OpenAI, da API MCP, do PostgreSQL ou do MongoDB deve ser comunicada como indisponibilidade temporária; não deve haver resposta de sucesso que silenciosamente ignore a recuperação RAG ou a memória conversacional.

## Requisitos e critérios de aceitação

| ID | Requisito | Critério de aceitação |
| --- | --- | --- |
| RF-01 | Iniciar atendimento identificado | Uma requisição válida sem `conversa_id` exige nome e mensagem, cria um UUID e retorna uma resposta em português. |
| RF-02 | Continuar conversa | Com um UUID existente associado ao mesmo nome normalizado, a API mantém o UUID e fornece ao gerador até cinco interações anteriores em ordem cronológica, seguidas pelo turno atual. A memória consultada é compartilhada entre conversas do mesmo nome, mas isolada de nomes diferentes. Um UUID válido desconhecido ou associado a outro nome retorna 404. |
| RF-03 | Validar a entrada | `nome` e `mensagem` são strings obrigatórias e não vazias após remover espaços das extremidades. O nome tem no máximo 120 caracteres; a mensagem, de 1 a 2.000. Um UUID inválido ou campos ausentes, vazios ou de tipo incorreto retornam 422. |
| RF-04 | Criar embedding da pergunta | A API de atendimento sempre gera, pela OpenAI, um embedding usando somente a mensagem do cliente e antes da consulta MCP. Falhas ou respostas inválidas do provedor não prosseguem como sucesso. |
| RF-05 | Recuperar conhecimento por MCP | A API de conhecimento oferece uma ferramenta MCP que recebe o embedding da pergunta e retorna até três trechos, ordenados do mais semelhante ao menos semelhante, consultados no pgvector. Cada resultado contém o texto do trecho; pode incluir metadados de origem para rastreabilidade interna. |
| RF-06 | Gerar resposta fundamentada | O prompt da OpenAI inclui a pergunta, as cinco interações anteriores recuperadas do MongoDB e os trechos recuperados. A resposta é em português, usa os trechos como fonte e não apresenta como fato informação que não esteja sustentada pelo contexto. O nome pode ser usado para tratamento, sem ser embutido no embedding. |
| RF-07 | Tratar ausência de contexto | Sem trechos úteis, o atendente informa que não encontrou base suficiente e não fabrica resposta. A busca retorna até três resultados; não há mínimo obrigatório. |
| RF-08 | Tratar falhas sem corromper histórico | Falha de embedding, busca MCP/banco, MongoDB, geração, tempo limite ou texto de resposta vazio retorna HTTP 503 na API de atendimento. Nenhuma interação incompleta é persistida. Uma conversa nova só passa a existir após resposta bem-sucedida. |
| RF-09 | Verificar disponibilidade | `GET /health` da API de atendimento responde `200` e `{"status":"ok"}` sem chamar OpenAI, MCP, PostgreSQL ou MongoDB. A API de conhecimento também disponibiliza verificação de saúde; ela deve refletir se consegue acessar o banco. |
| RF-10 | Manter memória persistente por usuário | A API consulta no MongoDB as cinco interações completas mais recentes do mesmo `nome` normalizado, incluindo interações de outros `conversa_id`, e as inclui no prompt em ordem cronológica antes da pergunta atual. Cada interação concluída é persistida com nome, `conversa_id`, pergunta, resposta e data/hora. |
| RNF-01 | Documentar APIs | O Swagger/OpenAPI do atendimento descreve os campos de entrada, a saída e erros. A interface de transporte MCP é documentada para uso interno pelos serviços. |
| RNF-02 | Executar localmente | Docker Compose inicia atendimento, API de conhecimento, PostgreSQL/pgvector e MongoDB, com volumes persistentes para os dados vetoriais e as interações. As portas publicadas no host ficam limitadas a loopback. |
| RNF-03 | Proteger configuração e dados | Chaves e credenciais vêm do ambiente e não aparecem em respostas ou logs. Logs não registram nomes, perguntas, respostas ou conteúdo integral dos trechos. O nome não é usado na consulta de embedding. |
| RNF-04 | Delimitar persistência | O MongoDB mantém as interações entre reinicializações e a API consulta somente as cinco interações anteriores mais recentes por nome normalizado para cada prompt. Os chunks e seus embeddings persistem separadamente no volume do PostgreSQL. |
| RNF-05 | Manter embeddings compatíveis | O modelo de embedding usado na ingestão e na consulta é o mesmo e sua dimensão corresponde à coluna vetorial. Uma troca de modelo/dimensão requer reprocessar os chunks antes de habilitar a busca. |
| RNF-06 | Isolar a memória por identidade informada | As consultas à memória usam o nome normalizado exato. Nomes iguais compartilham o histórico e nomes diferentes não devem compartilhar interações. O nome não é autenticação; a API não garante que quem informa um nome seja seu titular. |

## Contrato HTTP do atendimento

| Método | Rota | Sucesso | Erros previstos |
| --- | --- | --- | --- |
| GET | `/health` | 200 | — |
| POST | `/api/v1/atendimentos` | 200 | 404, 422, 503 |

O corpo de `POST /api/v1/atendimentos` contém:

| Campo | Obrigatório | Descrição |
| --- | --- | --- |
| `nome` | Sim | Nome informado pelo cliente para identificação e tratamento. |
| `mensagem` | Sim | Pergunta atual; 1 a 2.000 caracteres após trim. |
| `conversa_id` | Não | UUID de uma conversa existente; ausente ou `null` inicia uma conversa. |

A resposta contém `conversa_id`, `resposta` e `modo` (sempre `openai`). Os trechos recuperados são usados internamente no prompt e não precisam ser devolvidos no corpo público. Erros de negócio usam `{"detail":"Conversa não encontrada."}` para 404 e `{"detail":"Serviço de atendimento temporariamente indisponível."}` para 503. O 422 segue o formato de validação do FastAPI. Se as credenciais OpenAI estiverem ausentes ou o modo não for `openai`, a aplicação falha explicitamente ao iniciar.

## Contrato lógico da ferramenta MCP

A ferramenta de busca recebe o embedding da consulta e, opcionalmente, um limite limitado a três (padrão: três). Retorna uma lista ordenada com texto do chunk e, quando disponível, identificador e metadados de origem. O cliente MCP e o servidor MCP devem usar o transporte Streamable HTTP na rede interna do Compose; a API de atendimento é cliente, e a API de conhecimento é servidor MCP. A ferramenta não recebe o nome do cliente nem a pergunta em texto quando o embedding já foi calculado.

## Decisões adotadas para a implementação

- A ingestão lê arquivos `.md` e `.txt` da pasta `knowledge_docs/`. O script `python -m app.knowledge.ingest` gera embeddings em lotes e substitui transacionalmente os chunks da origem processada.
- O chunking limita cada trecho a 1.000 caracteres, com sobreposição de 150 caracteres, preservando limites de palavras. A origem relativa do arquivo e um identificador estável são armazenados junto ao texto.
- A ingestão e a consulta usam `text-embedding-3-small` com 1.536 dimensões. O esquema inicial do pgvector usa `vector(1536)`; mudar modelo ou dimensão exige atualizar o esquema e reprocessar todos os documentos.
- `nome` é obrigatório, removido de espaços nas extremidades e limitado a 120 caracteres. É incluído no prompt de geração para tratamento cordial, mas não no embedding. O valor normalizado é armazenado como chave da memória no MongoDB; não deve aparecer em logs. A comparação é exata e sensível a maiúsculas/minúsculas.
- Cada interação persistida no MongoDB contém o nome normalizado, `conversa_id`, pergunta, resposta e data/hora. A consulta seleciona as cinco interações mais recentes pelo nome e as apresenta em ordem cronológica. O `conversa_id` identifica a conversa para continuidade e validação, não limita a busca do histórico às interações daquela conversa.
- Não há limiar mínimo de similaridade configurado. A busca retorna até três resultados pela distância de cosseno; o modelo deve dizer que a base é insuficiente quando os trechos não sustentarem uma resposta.
