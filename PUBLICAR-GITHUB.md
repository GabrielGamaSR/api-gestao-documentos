# Publicar o MVP no GitHub — passo a passo

Preparado em 2026-12-06 para Gabriel. O projeto já tem CI: `.github/workflows/ci.yml`
roda os 7 testes a cada push/pull request (Python 3.12, `pytest -v`).

## 0. Antes de começar — pegar os arquivos do projeto

Os arquivos do MVP estão no workspace do Muse, não necessariamente no seu
computador ainda. Antes do passo 1, baixe/copie a pasta `mvp-python-starter`
para o seu computador (o Muse te envia o link/arquivo) e confirme que o Git
está instalado (`git --version` no terminal). Sem essa pasta no computador,
o `cd mvp-python-starter` do passo 1 não vai funcionar.

## 1. Na pasta do projeto

```bash
cd mvp-python-starter
git init
git add .
git status   # conferir: app.db, .env, __pycache__ e .venv NÃO devem aparecer (.gitignore já cobre)
git commit -m "MVP: API de gestão de documentos (FastAPI + JWT + testes)"
```

## 2. Criar o repositório no GitHub

No github.com → New repository → nome sugerido `api-gestao-documentos` →
público, **sem** README/.gitignore/license iniciais (o projeto já tem os seus).
Depois, na pasta do projeto:

```bash
git remote add origin https://github.com/GabrielGamaSR/api-gestao-documentos.git
git branch -M main
git push -u origin main
```

Ou, com GitHub CLI instalado: `gh repo create api-gestao-documentos --public --source=. --push`

## 3. Conferir

- A aba **Actions** do repositório deve mostrar o workflow "CI" verde (7 testes).
- Copiar o link do repositório para o LinkedIn (projeto 1) e para o e-mail da MKdigital.

## 4. Depois de publicar

- Deploy gratuito (Render/Railway/Fly.io) — trocar o `SECRET_KEY` antes.
- Colar o link do deploy no README e no LinkedIn.
- Próximos passos do projeto: migrações com Alembic, RAG de verdade
  (embeddings + busca por similaridade) e front-end simples de upload.
