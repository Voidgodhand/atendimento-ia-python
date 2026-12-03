import asyncio
from datetime import datetime
from uuid import uuid4

import pytest
from pymongo.errors import ServerSelectionTimeoutError

from app.repositories.conversas import ParConversa, RepositorioConversas
from app.services.erros import ErroAtendimento


class CursorFalso:
    def __init__(self, documentos, falhar=False):
        self.documentos = list(documentos)
        self.falhar = falhar
        self.limite = None

    def sort(self, chaves):
        for campo, direcao in reversed(chaves):
            self.documentos.sort(
                key=lambda documento: documento[campo],
                reverse=direcao < 0,
            )
        return self

    def limit(self, limite):
        self.limite = limite
        return self

    async def to_list(self, length):
        if self.falhar:
            raise ServerSelectionTimeoutError("timeout simulado")
        return self.documentos[: min(length, self.limite or length)]


class ColecaoFalsa:
    def __init__(self):
        self.documentos = []
        self.indices = []
        self.falha = None

    async def create_index(self, chaves, name):
        self.indices.append((chaves, name))
        return name

    async def find_one(self, filtro, projection=None):
        del projection
        return next(
            (
                documento
                for documento in self.documentos
                if all(documento.get(chave) == valor for chave, valor in filtro.items())
            ),
            None,
        )

    def find(self, filtro, projection=None):
        del projection
        documentos = [
            documento
            for documento in self.documentos
            if all(documento.get(chave) == valor for chave, valor in filtro.items())
        ]
        return CursorFalso(documentos, falhar=self.falha == "leitura")

    async def insert_one(self, documento):
        if self.falha == "gravacao":
            raise ServerSelectionTimeoutError("timeout simulado")
        registro = dict(documento)
        registro["_id"] = len(self.documentos) + 1
        self.documentos.append(registro)


class ClienteFalso:
    def __init__(self, colecao):
        self.colecao = colecao

    def __getitem__(self, nome):
        del nome
        return BancoFalso(self.colecao)

    async def close(self):
        return None


class BancoFalso:
    def __init__(self, colecao):
        self.colecao = colecao

    def __getitem__(self, nome):
        del nome
        return self.colecao


def criar_repositorio(monkeypatch, colecao):
    monkeypatch.setattr(
        "app.repositories.conversas.AsyncMongoClient",
        lambda *args, **kwargs: ClienteFalso(colecao),
    )
    return RepositorioConversas(
        "mongodb://localhost:27017",
        "atendimento_teste",
        "interacoes",
    )


def test_repositorio_consulta_cinco_interacoes_mais_recentes_em_ordem(
    monkeypatch,
):
    colecao = ColecaoFalsa()
    repositorio = criar_repositorio(monkeypatch, colecao)
    conversa_a = uuid4()
    conversa_b = uuid4()

    async def executar():
        for numero in range(1, 8):
            conversa_id = conversa_a if numero % 2 else conversa_b
            await repositorio.adicionar(
                "Ana Silva",
                conversa_id,
                ParConversa(f"Pergunta {numero}", f"Resposta {numero}"),
            )

        assert await repositorio.existe_conversa("Ana Silva", conversa_a)
        assert not await repositorio.existe_conversa("ANA SILVA", conversa_a)
        return await repositorio.obter_historico("Ana Silva")

    historico = asyncio.run(executar())

    assert historico == [
        ParConversa(f"Pergunta {numero}", f"Resposta {numero}")
        for numero in range(3, 8)
    ]
    assert len(colecao.indices) == 2
    registro = colecao.documentos[-1]
    assert registro["nome"] == "Ana Silva"
    assert registro["conversa_id"] == str(conversa_a)
    assert registro["pergunta"] == "Pergunta 7"
    assert registro["resposta"] == "Resposta 7"
    assert isinstance(registro["criada_em"], datetime)
    assert registro["criada_em"].utcoffset().total_seconds() == 0


@pytest.mark.parametrize(
    ("operacao", "falha"),
    [("obter_historico", "leitura"), ("adicionar", "gravacao")],
)
def test_repositorio_converte_timeout_mongodb_em_erro_atendimento(
    monkeypatch,
    operacao,
    falha,
):
    colecao = ColecaoFalsa()
    colecao.falha = falha
    repositorio = criar_repositorio(monkeypatch, colecao)

    async def executar():
        if operacao == "obter_historico":
            await repositorio.obter_historico("Ana")
        else:
            await repositorio.adicionar(
                "Ana",
                uuid4(),
                ParConversa("Pergunta", "Resposta"),
            )

    with pytest.raises(ErroAtendimento):
        asyncio.run(executar())
