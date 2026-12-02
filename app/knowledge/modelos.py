from dataclasses import dataclass


@dataclass(frozen=True)
class TrechoConhecimento:
    id: str
    texto: str
    origem: str
    similaridade: float | None = None
