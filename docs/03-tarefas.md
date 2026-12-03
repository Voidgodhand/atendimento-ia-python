# 03 — Tarefas de implementação

Use [01-especificacao.md](01-especificacao.md) como fonte das regras de negócio e [02-plano.md](02-plano.md) para as decisões técnicas. Implemente uma tarefa por vez. Marque o item apenas após verificar seu critério de conclusão. As tarefas T01–T05 registram a entrega base já realizada; elas não significam que o fluxo RAG esteja implementado.

## Etapa 1 — API base e contrato de atendimento

- [x] **T01 — Criar a estrutura do projeto.** Inspecionar o workspace e criar ou adaptar a aplicação FastAPI, o ambiente de dependências e a rota `GET /health`. **Rastreio** RF-09, RNF-01. **Conclui quando** `/health` responde com o JSON previsto e `/docs` abre localmente.
- [x] **T02 — Definir o contrato HTTP base.** Criar os modelos Pydantic e a rota `POST /api/v1/atendimentos`. Validar mensagem e UUID. Declarar exemplos e respostas 200, 404, 422 e 503. **Depende de** T01. **Rastreio** RF-01, RF-02, RF-03, RNF-01. **Conclui quando** o esquema OpenAPI descreve a rota e entradas inválidas recebem 422.
- [x] **T03 — Implementar atendimento e memória de conversa.** Criar o serviço, repositório e fluxo de atendimento com histórico. Preservar UUID nas continuações, isolar históricos e gravar apenas turnos concluídos. **Depende de** T02. **Rastreio** RF-01, RF-02, RF-06, RF-08, RNF-04. **Conclui quando** é possível iniciar e continuar uma conversa pelo Swagger e receber 404 com UUID válido desconhecido.

## Etapa 2 — Provedor de geração e execução em contêiner

- [x] **T04 — Integrar geração pela OpenAI.** Criar o provedor com Responses API, validar a configuração na inicialização e aplicar o tratamento de falhas. Preparar `.env.example` sem credenciais e excluir o `.env` real do Git. **Depende de** T03. **Rastreio** RF-06, RF-08, RNF-03. **Conclui quando** um cliente SDK substituto comprova a montagem do contexto e o retorno 503 sem alterar o histórico em caso de falha.
- [x] **T05 — Empacotar a API base para Docker.** Criar `Dockerfile`, `compose.yaml` e `.dockerignore`. Publicar a porta local 8000 e usar um worker. **Depende de** T04. **Rastreio** RF-09, RNF-02, RNF-03. **Conclui quando** o Compose sobe com configuração e credenciais e a API responde em `/health` e no Swagger.

## Etapa 3 — Testes da API base

- [x] **T06 — Automatizar a validação do fluxo base.** Cobrir saúde, OpenAPI, criação e continuidade de conversa, isolamento por UUID, últimos cinco pares em ordem, UUID desconhecido, limites da mensagem e falhas de geração sem gravação. Cobrir falha na criação e na continuação e confirmar memória limpa ao criar outra instância da aplicação (critério da versão base, substituído pela persistência MongoDB em T12). **Depende de** T04. **Rastreio** RF-01 a RF-03, RF-06, RF-08, RF-09, RNF-01, RNF-04. **Conclui quando** `python -m pytest -q` passa sem chave e sem rede.

## Etapa 4 — Base de conhecimento e RAG

- [x] **T08 — Fechar decisões da base e preparar infraestrutura vetorial.** Definir fontes `.md`/`.txt`, chunking de 1.000 caracteres com 150 de sobreposição, modelo `text-embedding-3-small` e dimensão 1.536, nome até 120 caracteres e ausência de limiar mínimo. Configurar PostgreSQL/pgvector no Compose, volume persistente e inicialização versionada do esquema. **Depende de** T05. **Rastreio** RF-05, RNF-02, RNF-04, RNF-05. **Conclui quando** decisões e configuração são consistentes, o banco inicia localmente com pgvector e a tabela comporta texto, vetor e metadados de origem.
- [x] **T09 — Criar API de conhecimento e ferramenta MCP.** Implementar o serviço separado, servidor MCP por Streamable HTTP, acesso parametrizado ao pgvector e processo controlado de ingestão. A busca recebe um embedding, verifica compatibilidade e retorna no máximo três chunks em ordem de similaridade; o health check verifica a conexão ao banco. **Depende de** T08. **Rastreio** RF-05, RF-09, RNF-01, RNF-02, RNF-05. **Conclui quando** integração local popula chunks de teste, invoca a ferramenta MCP e verifica conteúdo, ordenação, limite, dimensão e saúde do banco.
- [x] **T10 — Integrar recuperação RAG ao atendimento.** Tornar `nome` obrigatório. Gerar embedding somente da pergunta, buscar até três chunks via MCP e incluir histórico e contexto recuperado no prompt da OpenAI, delimitando os chunks como referência não confiável. Gravar turno apenas após resposta válida e mapear falhas de embeddings, MCP, banco ou geração para 503. **Depende de** T09. **Rastreio** RF-01 a RF-08, RNF-03, RNF-05. **Conclui quando** testes com provedores substitutos demonstram a ordem do fluxo, inclusão dos trechos e ausência de gravação em qualquer falha.
- [x] **T11 — Validar o RAG ponta a ponta e o Compose.** Subir os três serviços em rede privada, com volume persistente e inicialização ordenada. Validar atendimento HTTP com embedding/geração substituídos e MCP/PostgreSQL reais, além de ausência de resultados, falhas e persistência após reiniciar o banco. **Depende de** T10 e T06. **Rastreio** RF-04 a RF-09, RNF-02 a RNF-05. **Conclui quando** o Compose inicia os serviços, os chunks persistem e o atendimento recupera contexto via MCP antes da geração.

## Etapa 5 — Documentação e demonstração

- [x] **T07 — Documentar execução e executar o roteiro de demonstração.** Atualizar o README com variáveis, inicialização dos serviços, ingestão, endereços de saúde/Swagger, uso do UUID e limitações. Executar testes automatizados com provedores substituídos e validar o fluxo Docker com MCP e PostgreSQL reais. **Depende de** T06 e T11. **Rastreio** RNF-01 a RNF-05. **Conclui quando** o roteiro documentado sobe a aplicação RAG, popula a base e comprova recuperação de contexto antes da geração.

## Estado

As tarefas T01–T11 registram a entrega verificada até a integração RAG. T12–T13 implementam e validam a memória conversacional persistente em MongoDB, substituindo a memória temporária da versão inicial. O serviço de atendimento exige OpenAI e recuperação MCP/pgvector em runtime; para testes automatizados, os clientes externos devem ser substituídos por doubles controlados, sem caminho de simulação exposto pela API.

## Etapa 6 — Memória conversacional persistente

- [x] **T12 — Persistir e recuperar interações no MongoDB.** Adicionar o MongoDB ao Compose com volume persistente e configurar a conexão da API de atendimento. Substituir a memória temporária por persistência de interações completas com nome normalizado, `conversa_id`, pergunta, resposta e data/hora. Consultar as cinco interações mais recentes pelo nome exato (trim, sensível a maiúsculas/minúsculas), inclusive entre UUIDs diferentes, e incluí-las no prompt em ordem cronológica. Validar que um UUID de continuação pertence ao mesmo nome. **Depende de** T10 e T11. **Rastreio** RF-02, RF-06, RF-08, RF-10, RNF-02, RNF-04, RNF-06. **Conclui quando** a API usa o MongoDB para memória em runtime, a persistência sobrevive a reinicializações e nenhuma interação parcial é gravada. **Verificado** com MongoDB do Compose, incluindo leitura após recriar o cliente Mongo.
- [x] **T13 — Testar memória persistente e falhas MongoDB.** Cobrir consulta das cinco interações corretas e ordem do contexto, isolamento por nomes diferentes, compartilhamento entre UUIDs do mesmo nome, UUID inexistente ou associado a outro nome, persistência após recriar a aplicação e erros/timeouts de leitura ou gravação sem resposta de sucesso. **Depende de** T12. **Rastreio** RF-02, RF-08, RF-10, RNF-04, RNF-06. **Conclui quando** os testes automatizados verificam esses casos sem credenciais reais nem chamadas externas e os testes locais confirmam persistência no MongoDB do Compose. **Verificado** pela suíte pytest e pelo teste de integração local com o serviço MongoDB.

Todas as tarefas T01–T13 estão concluídas. A API grava somente interações completas no MongoDB e recupera as cinco mais recentes por nome normalizado; o `conversa_id` é validado contra esse nome e nomes diferentes permanecem isolados.
