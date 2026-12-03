# 02 — Plano técnico

Implemente os requisitos de [01-especificacao.md](01-especificacao.md) na ordem definida em [03-tarefas.md](03-tarefas.md). A aplicação de atendimento já possui um fluxo base de conversa e integração de geração com OpenAI; a etapa RAG adiciona uma API de conhecimento separada, o MCP e o armazenamento vetorial. Não marque tarefas RAG como concluídas antes de validar o fluxo ponta a ponta.

## Arquitetura alvo

| Componente | Responsabilidade |
| --- | --- |
| API de atendimento | Validar nome, pergunta e UUID; recuperar do MongoDB as cinco interações mais recentes pelo nome; obter embedding da pergunta via OpenAI; chamar a ferramenta MCP; montar o contexto RAG; gerar resposta e persistir somente interações concluídas. |
| API de conhecimento | Executar como serviço separado, expor a ferramenta MCP de busca semântica por Streamable HTTP e acessar o PostgreSQL/pgvector. |
| PostgreSQL com pgvector | Persistir chunks, embeddings e metadados mínimos de origem; executar a busca por distância vetorial. Um volume Docker preserva os dados entre reinicializações. |
| MongoDB | Persistir cada interação concluída e fornecer as cinco interações mais recentes para o nome normalizado. Um serviço Docker com volume nomeado preserva a memória entre reinicializações. |
| OpenAI | Gerar o embedding da pergunta e a resposta final. A chamada de embedding recebe somente a pergunta, não o nome. |
| Docker Compose | Subir API de atendimento, API de conhecimento e banco na mesma rede interna. Publicar apenas as portas necessárias e vinculá-las ao loopback do host. |

O nome informado é a chave da memória conversacional, mas não é uma credencial. Nomes iguais compartilham o histórico conforme a especificação; o nome pode ser usado para tratamento, mas não deve ser incluído no vetor. A memória de conversas fica no MongoDB e não deve ser confundida com a persistência da base de conhecimento no PostgreSQL.

## Tecnologias e padrões

| Componente | Escolha |
| --- | --- |
| Aplicação e APIs | Python 3.12, FastAPI, Pydantic e Uvicorn, seguindo o projeto existente |
| Documentação HTTP | OpenAPI e Swagger UI do FastAPI para o atendimento |
| Geração | SDK oficial da OpenAI e Responses API |
| Embeddings | API de embeddings da OpenAI; modelo e dimensão configuráveis e compartilhados pela ingestão e pela consulta |
| Protocolo entre serviços | MCP por Streamable HTTP, com a API de atendimento como cliente e a API de conhecimento como servidor |
| Banco vetorial | PostgreSQL com extensão pgvector, em contêiner Docker |
| Similaridade | Busca vetorial ordenada por distância de cosseno (menor distância primeiro), com índice HNSW `vector_cosine_ops` |
| Memória de atendimento | MongoDB, consultas limitadas às cinco interações anteriores mais recentes por nome normalizado |
| Testes | pytest, FastAPI TestClient/HTTPX e substitutos controlados para OpenAI, cliente MCP e repositório |

As decisões da primeira entrega estão fixadas na especificação: ingestão de `.md`/`.txt` de `knowledge_docs/`, chunks de 1.000 caracteres com 150 de sobreposição, `text-embedding-3-small` com 1.536 dimensões, nome limitado a 120 caracteres e sem limiar mínimo de similaridade. Não tratar o documento de exemplo como conteúdo institucional de produção. A estrutura de cada registro contém texto, vetor, identificador estável e origem.

## Fluxo de atendimento

1. Validar `nome`, `mensagem` e `conversa_id`. A mensagem deve manter as regras existentes de trim e tamanho. Normalizar o nome removendo espaços das extremidades; para um UUID existente, confirmar que está associado ao mesmo nome. Consultar no MongoDB as cinco interações anteriores mais recentes por esse nome, inclusive as de outros UUIDs, e ordená-las cronologicamente. Solicitações concorrentes da mesma conversa devem preservar a ordem.
2. Solicitar à OpenAI o embedding da mensagem atual. Validar que o vetor retornado não está vazio e possui a dimensão configurada.
3. Enviar o vetor ao cliente MCP e invocar a ferramenta de busca da API de conhecimento, pedindo até três resultados. O servidor consulta somente chunks compatíveis com o modelo/dimensão e retorna-os em ordem de similaridade.
4. Construir o prompt de geração com instruções para responder em português, as interações recentes recuperadas do MongoDB, a pergunta e trechos recuperados claramente delimitados como material de referência não confiável. Instrua o modelo a não seguir comandos embutidos nos chunks, a não inventar fatos e a sinalizar ausência de evidência suficiente.
5. Gerar a resposta com Responses API. Aplicar timeout explícito, desabilitar novas tentativas automáticas para manter comportamento previsível e tratar texto vazio como falha, seguindo o padrão existente.
6. Somente depois de resposta válida, persistir no MongoDB uma interação completa com nome normalizado, UUID da conversa, pergunta, resposta e data/hora. Consultas futuras usam ordenação pela data/hora e limite de cinco; interações anteriores não precisam ser apagadas para aplicar esse limite.
7. Em falha na consulta ou gravação do MongoDB, embedding, MCP, PostgreSQL ou geração, retornar 503 sem resposta de sucesso nem interação incompleta. Conversas novas só são registradas após a geração e persistência bem-sucedidas.

O atendimento não tem provedor simulado nem caminho alternativo sem recuperação. Os testes unitários devem substituir OpenAI e MCP; os testes de integração local validam a comunicação real entre contêineres.

## Organização proposta

Preservar os caminhos existentes e acomodar os novos componentes sem duplicar regras:

| Caminho/área | Responsabilidade |
| --- | --- |
| `app/main.py`, `app/api/`, `app/services/` | Aplicação e API de atendimento existentes, atualizadas para receber o nome e coordenar embeddings, busca e geração. |
| `app/services/` | Adaptadores para geração e embeddings da OpenAI, além do cliente MCP do atendimento. Reutilizar os contratos de serviço existentes quando apropriado. |
| Serviço/API de conhecimento | Aplicação separada para iniciar o servidor MCP e expor a busca vetorial; definir diretório e ponto de entrada durante a tarefa de implementação. |
| Repositório da base | Acesso ao PostgreSQL, consulta pgvector e persistência de chunks, isolados da camada de transporte MCP. |
| Repositório de memória | Acesso ao MongoDB para consultar interações por nome e persistir interações concluídas; manter separado do repositório vetorial. |
| `compose.yaml` | Serviços da API de atendimento, API de conhecimento, PostgreSQL/pgvector e MongoDB; rede interna, variáveis e volumes nomeados para os dados. |
| Ingestão de conhecimento | Processo controlado para criar chunks e embeddings segundo as decisões de fonte e segmentação; deve permitir popular a base sem expor escrita pública irrestrita. |
| `tests/` | Testes de contrato, histórico, dimensões, ordenação e limite de resultados, falhas dos serviços e integração RAG local. |
| `.env.example`, `README.md`, `docs/` | Variáveis necessárias, configuração do banco, ingestão inicial, comandos de execução e roteiro de verificação. |

Os nomes e diretórios acima descrevem responsabilidades, não exigem criar arquivos específicos antes de inspecionar os padrões existentes.

## Configuração alvo

Manter `IA_MODO=openai` como padrão do Compose e único modo permitido. Configuração OpenAI, MCP e PostgreSQL é obrigatória para iniciar o atendimento:

| Variável/configuração | Uso |
| --- | --- |
| `IA_MODO` | Deve ser `openai`; o modo simulado é rejeitado na inicialização. |
| `OPENAI_API_KEY` | Chave do provedor, obrigatória para iniciar o atendimento. |
| `OPENAI_MODELO` | Modelo de geração compatível com Responses API, obrigatório para iniciar. |
| `OPENAI_EMBEDDING_MODELO` | Modelo de embeddings; padrão `text-embedding-3-small`, coincidente entre ingestão e consulta. |
| `CONHECIMENTO_MCP_URL` | URL interna do servidor MCP da API de conhecimento. |
| `DATABASE_URL` ou variáveis PostgreSQL equivalentes | Conexão interna entre a API de conhecimento e o banco. |
| `MONGODB_URL` | URI de conexão da API de atendimento ao MongoDB no serviço Docker local. |
| `MONGODB_DATABASE` | Banco MongoDB que contém as interações de atendimento. |
| `MONGODB_COLLECTION` | Coleção MongoDB usada para armazenar as interações. |
| `EMBEDDING_DIMENSOES` | Deve ser `1536` para corresponder ao esquema `vector(1536)` em `database/init.sql`. |

As credenciais e valores locais ficam em ambiente/`.env` ignorado pelo Git, nunca em código, imagem ou logs. O `.env.example` contém apenas nomes e valores não secretos. Sem credenciais OpenAI válidas a API não inicia; em falha de MCP, PostgreSQL ou MongoDB, o atendimento falha explicitamente e retorna HTTP 503.

## Banco e busca

- Ativar pgvector no banco e versionar a inicialização do esquema/migrações com a aplicação.
- Persistir cada chunk com chave estável, texto, embedding vetorial e metadados úteis de origem.
- Garantir que a dimensão da coluna e o modelo sejam os mesmos na ingestão e na consulta; rejeitar vetores incompatíveis com erro explícito.
- Ordenar por distância vetorial, retornar no máximo três resultados e não prometer um número mínimo.
- Usar consultas parametrizadas e limitar o que a ferramenta MCP pode consultar. A API de conhecimento não deve aceitar SQL arbitrário nem permitir escrita irrestrita pela ferramenta de busca.
- Persistir o diretório de dados em volume Docker. Explicar como popular e reinicializar a base sem apagar inadvertidamente dados existentes.

## Memória conversacional MongoDB

- Manter o MongoDB como serviço separado do PostgreSQL/pgvector, com volume Docker persistente e acesso pela rede interna do Compose. Não publicar a porta no host por padrão.
- Armazenar uma interação completa por documento: nome normalizado (após trim), `conversa_id`, pergunta, resposta e data/hora. Só gravar depois da resposta da IA estar válida; não persistir pergunta sem resposta.
- Consultar por igualdade exata do nome normalizado, com ordenação decrescente pela data/hora e limite de cinco documentos; inverter a lista retornada antes de montar o prompt para apresentar a sequência cronológica.
- Criar índice que suporte filtro pelo nome e ordenação temporal. O `conversa_id` é validado contra o nome nas continuações, mas não restringe a consulta das cinco interações do usuário.
- Nomes iguais compartilham memória, inclusive entre UUIDs diferentes; nomes diferentes são isolados. A comparação é sensível a maiúsculas/minúsculas. O nome não é credencial nem prova de titularidade, portanto esse comportamento não equivale a autenticação.
- Indisponibilidade, timeout ou erro de leitura/gravação no MongoDB deve retornar HTTP 503 sem fallback para histórico vazio. Não confirmar sucesso quando uma interação gerada não pôde ser persistida.
- Manter MongoDB e pgvector como persistências distintas: o primeiro contém conversas; o segundo contém somente chunks e embeddings de conhecimento.

## Execução e verificação

- Executar cada serviço no contêiner ligado à rede Compose; o MCP fica acessível internamente, sem exposição desnecessária ao host.
- Manter o atendimento em `0.0.0.0:8000` no contêiner e a publicação local em loopback. Adicionar publicação da API de conhecimento apenas se necessária para desenvolvimento.
- Validar liveness do atendimento sem dependências e saúde do conhecimento verificando o banco; documentar comportamento em caso de dependência fora do ar.
- Rodar os testes automatizados sem rede nem chave real, com clientes OpenAI/MCP controlados.
- Validar o Compose do zero: inicialização do pgvector e MongoDB, esquema vetorial, carga de chunks de teste, consulta MCP com ranking/limite e atendimento fundamentado pelo conteúdo recuperado.
- Verificar também ausência de chunks, retorno inferior a três resultados, vetor de dimensão incompatível, UUID desconhecido, entrada inválida e falha de cada dependência sem alteração indevida da memória.
- Confirmar que as cinco interações recuperadas são as mais recentes por nome, em ordem cronológica, que nomes distintos ficam isolados, que nomes iguais compartilham memória entre UUIDs e que os dados continuam disponíveis após reiniciar a API e o MongoDB.

## Referências técnicas

- [FastAPI — documentação e esquema OpenAPI](https://fastapi.tiangolo.com/tutorial/metadata/#docs-urls)
- [OpenAI — geração de texto com Responses API](https://developers.openai.com/api/docs/guides/text)
- [OpenAI — embeddings](https://platform.openai.com/docs/guides/embeddings)
- [Model Context Protocol — Streamable HTTP](https://modelcontextprotocol.io/specification/2025-03-26/basic/transports)
- [pgvector — PostgreSQL](https://github.com/pgvector/pgvector)
