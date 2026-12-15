from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from .database import DATABASE_URL, Base, engine
from .routers import auth, documents

# Desenvolvimento local (SQLite): cria as tabelas automaticamente.
# Em produção (PostgreSQL), use as migrações Alembic: `alembic upgrade head`.
if DATABASE_URL.startswith("sqlite"):
    Base.metadata.create_all(bind=engine)

app = FastAPI(title="API de Gestão de Documentos", version="0.3.0")
app.include_router(auth.router)
app.include_router(documents.router)

_DEMO_HTML = Path(__file__).parent / "static" / "demo.html"


@app.get("/", include_in_schema=False)
@app.get("/demo", include_in_schema=False)
def demo():
    """Página de demonstração (HTML/CSS/JS puro) servida pela própria API."""
    return FileResponse(_DEMO_HTML, media_type="text/html")


@app.get("/health")
def health():
    return {"status": "ok"}
