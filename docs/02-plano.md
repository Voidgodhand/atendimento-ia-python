# 02 — Plano técnico

Implemente os requisitos de [01-especificacao.md](01-especificacao.md) na ordem definida em [03-tarefas.md](03-tarefas.md). A aplicação de atendimento já possui um fluxo base de conversa e integração de geração com OpenAI; a etapa RAG adiciona uma API de conhecimento separada, o MCP e o armazenamento vetorial. Não marque tarefas RAG como concluídas antes de validar o fluxo ponta a ponta.

## Arquitetura alvo

| Componente | Responsabilidade |
| --- | --- |
| API de atendimento | Validar nome, pergunta e UUID; recuperar histórico; obter embedding da pergunta via OpenAI; chamar a ferramenta MCP; montar o contexto RAG; gerar resposta e gravar somente turnos concluídos. |
| API de conhecimento | Executar como serviço separado, expor a ferramenta MCP de busca semântica por Streamable HTTP e acessar o PostgreSQL/pgvector. |
| PostgreSQL com pgvector | Persistir chunks, embeddings e metadados mínimos de origem; executar a busca por distância vetorial. Um volume Docker preserva os dados entre reinicializações. |
| OpenAI | Gerar o embedding da pergunta e a resposta final. A chamada de embedding recebe somente a pergunta, não o nome. |
| Docker Compose | Subir API de atendimento, API de conhecimento e banco na mesma rede interna. Publicar apenas as portas necessárias e vinculá-las ao loopback do host. |

O nome informado é um identificador de atendimento, não uma credencial. A API pode usá-lo para tratamento, conforme decisão registrada na especificação, mas não deve incluí-lo no vetor. O histórico de conversa continua temporário em memória; não confundir esse repositório com a persistência da base de conhecimento.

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
| Memória de atendimento | Repositório em memória, até cinco pares por UUID |
| Testes | pytest, FastAPI TestClient/HTTPX e substitutos controlados para OpenAI, cliente MCP e repositório |

As decisões da primeira entrega estão fixadas na especificação: ingestão de `.md`/`.txt` de `knowledge_docs/`, chunks de 1.000 caracteres com 150 de sobreposição, `text-embedding-3-small` com 1.536 dimensões, nome limitado a 120 caracteres e sem limiar mínimo de similaridade. Não tratar o documento de exemplo como conteúdo institucional de produção. A estrutura de cada registro contém texto, vetor, identificador estável e origem.

## Fluxo de atendimento

1. Validar `nome`, `mensagem` e `conversa_id`. A mensagem deve manter as regras existentes de trim e tamanho. Para uma conversa existente, serializar solicitações concorrentes com o mesmo UUID e carregar até cinco pares anteriores.
2. Solicitar à OpenAI o embedding da mensagem atual. Validar que o vetor retornado não está vazio e possui a dimensão configurada.
3. Enviar o vetor ao cliente MCP e invocar a ferramenta de busca da API de conhecimento, pedindo até três resultados. O servidor consulta somente chunks compatíveis com o modelo/dimensão e retorna-os em ordem de similaridade.
4. Construir o prompt de geração com instruções para responder em português, histórico recente, pergunta e trechos recuperados claramente delimitados como material de referência não confiável. Instrua o modelo a não seguir comandos embutidos nos chunks, a não inventar fatos e a sinalizar ausência de evidência suficiente.
5. Gerar a resposta com Responses API. Aplicar timeout explícito, desabilitar novas tentativas automáticas para manter comportamento previsível e tratar texto vazio como falha, seguindo o padrão existente.
6. Somente depois de resposta válida, gravar a pergunta e a resposta como um par e manter os cinco pares mais recentes. Em falha no embedding, MCP, PostgreSQL ou geração, retornar 503 sem acrescentar um turno incompleto. Conversas novas só são registradas após o sucesso.

O atendimento não tem provedor simulado nem caminho alternativo sem recuperação. Os testes unitários devem substituir OpenAI e MCP; os testes de integração local validam a comunicação real entre contêineres.

## Organização proposta

Preservar os caminhos existentes e acomodar os novos componentes sem duplicar regras:

| Caminho/área | Responsabilidade |
| --- | --- |
| `app/main.py`, `app/api/`, `app/services/` | Aplicação e API de atendimento existentes, atualizadas para receber o nome e coordenar embeddings, busca e geração. |
| `app/services/` | Adaptadores para geração e embeddings da OpenAI, além do cliente MCP do atendimento. Reutilizar os contratos de serviço existentes quando apropriado. |
| Serviço/API de conhecimento | Aplicação separada para iniciar o servidor MCP e expor a busca vetorial; definir diretório e ponto de entrada durante a tarefa de implementação. |
| Repositório da base | Acesso ao PostgreSQL, consulta pgvector e persistência de chunks, isolados da camada de transporte MCP. |
| `compose.yaml` | Serviços da API de atendimento, API de conhecimento e PostgreSQL/pgvector; rede interna, variáveis e volume nomeado para os dados. |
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
| `EMBEDDING_DIMENSOES` | Deve ser `1536` para corresponder ao esquema `vector(1536)` em `database/init.sql`. |

As credenciais e valores locais ficam em ambiente/`.env` ignorado pelo Git, nunca em código, imagem ou logs. O `.env.example` contém apenas nomes e valores não secretos. Sem credenciais OpenAI válidas a API não inicia; em falha de MCP ou banco, a busca falha explicitamente e o atendimento retorna HTTP 503.

## Banco e busca

- Ativar pgvector no banco e versionar a inicialização do esquema/migrações com a aplicação.
- Persistir cada chunk com chave estável, texto, embedding vetorial e metadados úteis de origem.
- Garantir que a dimensão da coluna e o modelo sejam os mesmos na ingestão e na consulta; rejeitar vetores incompatíveis com erro explícito.
- Ordenar por distância vetorial, retornar no máximo três resultados e não prometer um número mínimo.
- Usar consultas parametrizadas e limitar o que a ferramenta MCP pode consultar. A API de conhecimento não deve aceitar SQL arbitrário nem permitir escrita irrestrita pela ferramenta de busca.
- Persistir o diretório de dados em volume Docker. Explicar como popular e reinicializar a base sem apagar inadvertidamente dados existentes.

## Execução e verificação

- Executar cada serviço no contêiner ligado à rede Compose; o MCP fica acessível internamente, sem exposição desnecessária ao host.
- Manter o atendimento em `0.0.0.0:8000` no contêiner e a publicação local em loopback. Adicionar publicação da API de conhecimento apenas se necessária para desenvolvimento.
- Validar liveness do atendimento sem dependências e saúde do conhecimento verificando o banco; documentar comportamento em caso de dependência fora do ar.
- Rodar os testes automatizados sem rede nem chave real, com clientes OpenAI/MCP controlados.
- Validar o Compose do zero: inicialização do pgvector, esquema, carga de chunks de teste, consulta MCP com ranking/limite e atendimento fundamentado pelo conteúdo recuperado.
- Verificar também ausência de chunks, retorno inferior a três resultados, vetor de dimensão incompatível, UUID desconhecido, entrada inválida e falha de cada dependência sem alteração indevida do histórico.

## Referências técnicas

- [FastAPI — documentação e esquema OpenAPI](https://fastapi.tiangolo.com/tutorial/metadata/#docs-urls)
- [OpenAI — geração de texto com Responses API](https://developers.openai.com/api/docs/guides/text)
- [OpenAI — embeddings](https://platform.openai.com/docs/guides/embeddings)
- [Model Context Protocol — Streamable HTTP](https://modelcontextprotocol.io/specification/2025-03-26/basic/transports)
- [pgvector — PostgreSQL](https://github.com/pgvector/pgvector)
