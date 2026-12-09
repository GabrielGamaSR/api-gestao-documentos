from fastapi import FastAPI

from .database import DATABASE_URL, Base, engine
from .routers import auth, documents

# Desenvolvimento local (SQLite): cria as tabelas automaticamente.
# Em produção (PostgreSQL), use as migrações Alembic: `alembic upgrade head`.
if DATABASE_URL.startswith("sqlite"):
    Base.metadata.create_all(bind=engine)

app = FastAPI(title="API de Gestão de Documentos", version="0.2.0")
app.include_router(auth.router)
app.include_router(documents.router)


@app.get("/health")
def health():
    return {"status": "ok"}
