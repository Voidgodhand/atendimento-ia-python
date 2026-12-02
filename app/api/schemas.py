from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AtendimentoRequest(BaseModel):
    nome: str = Field(
        min_length=1,
        max_length=120,
        description="Nome do cliente para identificação e tratamento.",
        json_schema_extra={"examples": ["Ana Silva"]},
    )
    conversa_id: UUID | None = Field(
        default=None,
        description="UUID da conversa existente; informe null para abrir uma nova.",
        json_schema_extra={
            "examples": [
                None,
                "5ac95013-8f19-4384-8356-bc9318df1ca0",
            ]
        },
    )
    mensagem: str = Field(
        description="Mensagem do aluno.",
        json_schema_extra={
            "examples": [
                "O que é uma API REST?",
                "Pode dar um exemplo em Python?",
            ]
        },
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"nome": "Ana Silva", "mensagem": "O que é uma API REST?"},
                {
                    "nome": "Ana Silva",
                    "conversa_id": "5ac95013-8f19-4384-8356-bc9318df1ca0",
                    "mensagem": "Pode dar um exemplo em Python?",
                },
            ]
        }
    )

    @field_validator("nome", mode="before")
    @classmethod
    def validar_nome(cls, valor: object) -> str:
        if not isinstance(valor, str):
            raise ValueError("nome deve ser uma string")

        nome = valor.strip()
        if not 1 <= len(nome) <= 120:
            raise ValueError("nome deve conter de 1 a 120 caracteres")
        return nome

    @field_validator("mensagem", mode="before")
    @classmethod
    def validar_mensagem(cls, valor: object) -> str:
        if not isinstance(valor, str):
            raise ValueError("mensagem deve ser uma string")

        mensagem = valor.strip()
        if not 1 <= len(mensagem) <= 2_000:
            raise ValueError(
                "mensagem deve conter de 1 a 2000 caracteres"
            )
        return mensagem


class AtendimentoResponse(BaseModel):
    conversa_id: UUID
    resposta: str
    modo: Literal["openai"]

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "conversa_id": "5ac95013-8f19-4384-8356-bc9318df1ca0",
                    "resposta": "Uma API REST disponibiliza recursos por meio de HTTP.",
                    "modo": "openai",
                }
            ]
        }
    )


class ErrorResponse(BaseModel):
    detail: str

