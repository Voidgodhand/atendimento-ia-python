from fastapi import FastAPI

from app.api.rotas import router


app = FastAPI(
    title="Atendimento educacional",
    description="API REST para atendimento educacional com modo simulado.",
)

app.include_router(router)
