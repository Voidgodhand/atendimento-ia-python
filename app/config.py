import os
from dataclasses import dataclass
from typing import Literal

from dotenv import load_dotenv


IaModo = Literal["openai"]


@dataclass(frozen=True)
class Configuracao:
    ia_modo: IaModo
    openai_api_key: str | None = None
    openai_modelo: str | None = None
    openai_embedding_modelo: str = "text-embedding-3-small"
    embedding_dimensoes: int = 1536
    conhecimento_mcp_url: str = "http://conhecimento:8001/mcp"
    database_url: str = (
        "postgresql://atendimento:atendimento_dev@db:5432/conhecimento"
    )
    mongodb_url: str = "mongodb://mongo:27017"
    mongodb_database: str = "atendimento"
    mongodb_collection: str = "interacoes"

    def __post_init__(self) -> None:
        if self.ia_modo != "openai":
            raise ValueError(
                "IA_MODO deve ser 'openai'; o modo simulado não é suportado."
            )

        if self.embedding_dimensoes != 1536:
            raise ValueError(
                "EMBEDDING_DIMENSOES deve ser 1536 para corresponder ao esquema pgvector."
            )

        if not self.openai_api_key or not self.openai_api_key.strip():
            raise ValueError(
                "OPENAI_API_KEY é obrigatória para o atendimento RAG."
            )
        if not self.openai_modelo or not self.openai_modelo.strip():
            raise ValueError(
                "OPENAI_MODELO é obrigatório para o atendimento RAG."
            )
        if not self.openai_embedding_modelo.strip():
            raise ValueError("OPENAI_EMBEDDING_MODELO não pode ser vazio.")
        if not self.mongodb_url.strip():
            raise ValueError("MONGODB_URL não pode ser vazio.")
        if not self.mongodb_database.strip():
            raise ValueError("MONGODB_DATABASE não pode ser vazio.")
        if not self.mongodb_collection.strip():
            raise ValueError("MONGODB_COLLECTION não pode ser vazio.")

    @classmethod
    def do_ambiente(cls) -> "Configuracao":
        load_dotenv()
        modo = os.getenv("IA_MODO", "openai").strip().lower()
        if modo != "openai":
            raise ValueError(
                "IA_MODO deve ser 'openai'; o modo simulado não é suportado."
            )

        return cls(
            ia_modo="openai",
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip() or None,
            openai_modelo=os.getenv("OPENAI_MODELO", "").strip() or None,
            openai_embedding_modelo=os.getenv(
                "OPENAI_EMBEDDING_MODELO",
                "text-embedding-3-small",
            ).strip(),
            embedding_dimensoes=int(os.getenv("EMBEDDING_DIMENSOES", "1536")),
            conhecimento_mcp_url=os.getenv(
                "CONHECIMENTO_MCP_URL",
                "http://conhecimento:8001/mcp",
            ).strip(),
            database_url=os.getenv(
                "DATABASE_URL",
                "postgresql://atendimento:atendimento_dev@db:5432/conhecimento",
            ).strip(),
            mongodb_url=os.getenv(
                "MONGODB_URL",
                "mongodb://mongo:27017",
            ).strip(),
            mongodb_database=os.getenv(
                "MONGODB_DATABASE",
                "atendimento",
            ).strip(),
            mongodb_collection=os.getenv(
                "MONGODB_COLLECTION",
                "interacoes",
            ).strip(),
        )
