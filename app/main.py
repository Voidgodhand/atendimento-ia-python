from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI

from app.api.rotas import router
from app.config import Configuracao
from app.repositories.conversas import (
    RepositorioConversas,
    RepositorioMemoria,
)
from app.services.atendimento import AtendimentoService
from app.services.conhecimento import ClienteConhecimentoMCP
from app.services.embeddings import EmbeddingsOpenAI
from app.services.provedores import ProvedorOpenAI


def create_app(
    configuracao: Configuracao | None = None,
    repositorio: RepositorioMemoria | None = None,
) -> FastAPI:
    configuracao = configuracao or Configuracao.do_ambiente()

    if repositorio is None:
        repositorio = RepositorioConversas(
            url=configuracao.mongodb_url,
            banco=configuracao.mongodb_database,
            colecao=configuracao.mongodb_collection,
        )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
        try:
            yield
        finally:
            await repositorio.fechar()

    app = FastAPI(
        title="Atendente educacional",
        description="API REST para atendimento educacional com IA.",
        lifespan=lifespan,
    )

    provedor = ProvedorOpenAI(
        api_key=configuracao.openai_api_key or "",
        modelo=configuracao.openai_modelo or "",
    )
    embeddings = EmbeddingsOpenAI(
        api_key=configuracao.openai_api_key or "",
        modelo=configuracao.openai_embedding_modelo,
        dimensoes=configuracao.embedding_dimensoes,
    )
    conhecimento = ClienteConhecimentoMCP(
        url=configuracao.conhecimento_mcp_url,
    )
    app.state.atendimento_service = AtendimentoService(
        repositorio=repositorio,
        provedor=provedor,
        embeddings=embeddings,
        conhecimento=conhecimento,
    )
    app.include_router(router)
    return app


app = create_app()
