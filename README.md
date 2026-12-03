# atendimento-ia-python

API de atendimento educacional com memória conversacional persistente no MongoDB e recuperação de conhecimento (RAG) via MCP, PostgreSQL e pgvector.

## Iniciar para testar

Docker Desktop deve estar em execução. Na raiz do projeto:

```powershell
docker compose up --build -d
```

O atendimento sempre roda com OpenAI e RAG. Configure `OPENAI_API_KEY` e `OPENAI_MODELO` no `.env` antes de iniciar. Docker Compose inicia a API, o servidor MCP da base de conhecimento, o PostgreSQL/pgvector e o MongoDB para memória conversacional. Endereços publicados somente no computador local:

- Atendimento e Swagger: <http://localhost:8000/docs> (porta padrão; configurável por `PORTA_HOST`)
- Saúde do atendimento: <http://localhost:8000/health> (porta padrão)
- Saúde da base de conhecimento: <http://localhost:8001/health> (porta padrão; configurável por `CONHECIMENTO_PORTA_HOST`)

No Swagger, execute `POST /api/v1/atendimentos` com nome e pergunta:

```json
{
  "nome": "Ana Silva",
  "mensagem": "O que é uma API REST?"
}
```

O endpoint de atendimento não possui modo de simulação: cada pergunta recupera as cinco interações anteriores do MongoDB, gera embedding, consulta a base via MCP e envia o histórico e o contexto recuperado para geração com OpenAI. Sem credenciais válidas, a API não inicia; falhas de embedding, MCP, bancos ou geração retornam HTTP 503.

## Ativar o fluxo RAG com OpenAI

1. Copie `.env.example` para `.env` e preencha `OPENAI_API_KEY` e `OPENAI_MODELO`. `IA_MODO` deve ser `openai`; qualquer outro modo é rejeitado.
2. O embedding padrão é `text-embedding-3-small` com 1.536 dimensões. Se alterar a dimensão, atualize também `database/init.sql` e recrie a base vetorial de forma deliberada; não reutilize vetores de modelos incompatíveis.
3. Adicione documentos `.md` ou `.txt` à pasta `knowledge_docs/`. O arquivo `introducao_a_api_rest.md` é apenas material de demonstração.
4. Inicie/recrie os serviços com `docker compose up --build -d`.
5. Popule ou atualize os chunks da base:

   ```powershell
   docker compose exec api python -m app.knowledge.ingest --source coti_informatica.txt
   ```

O processo divide o texto em chunks de até 1.000 caracteres, com sobreposição de 150 caracteres, gera embeddings em lotes e substitui atomicamente os chunks da origem processada. `--source` limita a ingestão ao arquivo indicado; sem essa opção, todos os arquivos `.md` e `.txt` são processados. A primeira carga requer acesso à OpenAI e ao PostgreSQL. Os dados permanecem no volume `conhecimento_pgdata`.

Cada pergunta segue o fluxo embedding da pergunta → ferramenta MCP `buscar_chunks` (até três resultados por similaridade de cosseno) → geração da resposta com histórico e trechos de referência. O nome é usado apenas no prompt de geração, nunca no embedding. Se a base não tiver evidência suficiente, o atendente deve informar isso em vez de inventar fatos.

O servidor MCP fica na rede Docker e também é publicado em loopback na porta 8001 para desenvolvimento. PostgreSQL e MongoDB não publicam portas no host. Os chunks ficam no volume `conhecimento_pgdata`; as interações ficam no volume `atendimento_mongo_data`. Não use as credenciais padrão locais em um ambiente compartilhado ou de produção.

## Continuidade de conversa

Copie o `conversa_id` da resposta e envie-o na próxima chamada, mantendo nome e pergunta:

```json
{
  "nome": "Ana Silva",
  "conversa_id": "UUID-RETORNADO-PELA-API",
  "mensagem": "Pode dar um exemplo?"
}
```

A memória persiste as interações no MongoDB entre reinicializações e recupera as cinco mais recentes para compor cada prompt. A chave é o nome após remover espaços nas extremidades, comparado exatamente e com distinção entre maiúsculas e minúsculas; nomes iguais compartilham histórico mesmo entre `conversa_id` diferentes. O `conversa_id` identifica a conversa e continua associado ao mesmo nome. Nome não é autenticação: a API não confirma a titularidade, portanto usuários com o mesmo nome informado compartilham a memória.

## Testes e diagnóstico

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

Os testes automatizados usam substitutos controlados e não chamam a OpenAI nem precisam do banco. Para acompanhar os serviços:

```powershell
docker compose ps
docker compose logs -f api conhecimento db mongo
```

O endpoint `/health` da API confirma apenas que o processo de atendimento está de pé. Falhas de leitura ou gravação no MongoDB são reportadas como HTTP 503 no atendimento, sem fallback para histórico vazio. `/health` do conhecimento retorna indisponibilidade quando não consegue consultar o PostgreSQL.
