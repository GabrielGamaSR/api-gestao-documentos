from fastapi import FastAPI

from .database import Base, engine
from .routers import auth, documents

Base.metadata.create_all(bind=engine)

app = FastAPI(title="API de Gestão de Documentos", version="0.1.0")
app.include_router(auth.router)
app.include_router(documents.router)


@app.get("/health")
def health():
    return {"status": "ok"}
