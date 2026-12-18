# API de Gestão de Documentos — v2 com RAG (Python / FastAPI)

[![CI](https://github.com/GabrielGamaSR/api-gestao-documentos/actions/workflows/ci.yml/badge.svg)](https://github.com/GabrielGamaSR/api-gestao-documentos/actions/workflows/ci.yml)

**API no ar:** https://api-gestao-documentos.onrender.com · **Demonstração:** https://api-gestao-documentos.onrender.com/demo · Docs interativas: https://api-gestao-documentos.onrender.com/docs

Projeto de portfólio: uma API REST onde o usuário faz upload de um documento (nota fiscal, recibo, contrato), a API extrai o texto, guarda os dados estruturados e responde perguntas em linguagem natural — "quanto foi gasto em novembro?" ou "qual o valor do aluguel?".

A **v2** troca a resposta por regras por **RAG de verdade**: o texto é dividido em chunks, os trechos relevantes são recuperados por similaridade e a resposta é gerada por LLM (quando configurado) ou montada com os trechos citados (modo extrativo, sem custo). O schema agora tem migrações Alembic e o deploy no Render está pronto (`render.yaml` + `DEPLOY.md`).

Stack: **Python + FastAPI** — a stack da vaga da MKdigital (Python/FastAPI) e base também para dados/IA.

![Página de demonstração: conta demo, envio de documento com OCR e pergunta com fontes citadas](docs/screenshots/demo.jpg)

## O que está pronto (v2, testado em 2026-12-09)

- `POST /auth/register` · `POST /auth/login` — JWT, senha com hash (PBKDF2, nunca em texto claro)
- `POST /documents` — upload de PDF, TXT ou **imagem (PNG/JPG)**; extrai texto, classifica o tipo, identifica o valor total (R$) e **indexa o documento em chunks** para o RAG. Foto de recibo/nota e **PDF escaneado** (sem texto) são lidos por **OCR com modelo de visão** (ver seção OCR abaixo)
- `GET /` e `GET /demo` — **página de demonstração** em HTML/CSS/JS puro servida pela própria API: criar conta, enviar documento (incluindo foto, para ver o OCR), listar e perguntar com fontes citadas
- `GET /documents?tipo=nota_fiscal&mes=2026-11` — listagem com filtros
- `GET /documents/{id}` · `DELETE /documents/{id}` · `GET /documents/{id}/resumo`
- `POST /documents/perguntas` — **RAG**: recupera os trechos relevantes e responde com LLM (`fonte: "rag"`) ou com os trechos citados (`fonte: "extrativo"`); perguntas de soma/total usam os valores extraídos (`fonte: "estruturado"`). A resposta cita as fontes (`fontes: [{documento_id, nome_arquivo, trecho, score}]`).
- `GET /documents/{id}/perguntas?pergunta=...` — pergunta restrita a um único documento
- **26 testes automatizados passando** (`python -m pytest -v`): auth, upload, filtros, erro 404, sem token (401), resumo/perguntas (v1) + chunking, recuperação TF-IDF, fallback extrativo, LLM mockado e pergunta por documento (v2) + OCR de imagem/PDF escaneado mockado, erros 415/422 e página de demonstração (v3)

## Teste rápido (API no ar)

```bash
# 1. Criar conta
curl -X POST https://api-gestao-documentos.onrender.com/auth/register \
  -H "Content-Type: application/json" \
  -d '{"nome": "Teste", "email": "teste@exemplo.com", "senha": "senha123"}'

# 2. Login (copie o access_token da resposta)
curl -X POST https://api-gestao-documentos.onrender.com/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "teste@exemplo.com", "senha": "senha123"}'

# 3. Enviar um documento de exemplo (troque TOKEN pelo access_token)
echo "Contrato de aluguel: valor mensal R$ 1.850,00, vencimento dia 10." > aluguel.txt
curl -X POST https://api-gestao-documentos.onrender.com/documents \
  -H "Authorization: Bearer TOKEN" \
  -F "file=@aluguel.txt"

# 4. Perguntar sobre os documentos
curl -X POST https://api-gestao-documentos.onrender.com/documents/perguntas \
  -H "Authorization: Bearer TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"pergunta": "Qual o valor do aluguel?"}'
```

No plano gratuito do Render, a API "dorme" após ~15 min sem uso — a primeira requisição pode levar ~1 min (cold start).

## OCR (imagem e PDF escaneado)

O upload aceita foto de documento (PNG/JPG/JPEG) e PDF escaneado. Como o plano gratuito do Render não garante binários de sistema (Tesseract/Poppler), o OCR usa um **modelo de visão** pela mesma API compatível com OpenAI do RAG — mesma chave, só muda o modelo (`OPENAI_VISION_MODEL`, padrão `qwen/qwen3.8-27b`, o modelo de visão atual da Groq). Páginas de PDF escaneado são renderizadas com `pypdfium2` (wheel com PDFium embutido), até 5 páginas por documento; imagens grandes são reduzidas automaticamente para caber no limite do provedor.

Sem `OPENAI_API_KEY`, imagem/PDF escaneado retornam **422** com explicação (nunca 500); tipo de arquivo não suportado retorna **415**.

Para testar: abra a [página de demonstração](https://api-gestao-documentos.onrender.com/demo), crie a conta de demonstração e envie uma foto de um recibo — depois pergunte o valor. Ou via curl, com o TOKEN do passo 2 acima:

```bash
curl -X POST https://api-gestao-documentos.onrender.com/documents \
  -H "Authorization: Bearer TOKEN" \
  -F "file=@recibo.jpg"
```

## Como rodar (local, sem Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # opcional; preencha OPENAI_API_KEY para o modo LLM
uvicorn app.main:app --reload
# Docs interativas: http://localhost:8000/docs
```

Por padrão usa SQLite (`app.db`), para começar sem instalar nada. Para PostgreSQL, defina `DATABASE_URL` (ver `.env.example`) ou use o Docker abaixo.

## Variáveis de ambiente

| Variável | Padrão | O que faz |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./app.db` | Banco de dados (PostgreSQL em produção). |
| `SECRET_KEY` | `troque-este-segredo...` | Segredo do JWT. **Troque antes do deploy.** |
| `OPENAI_API_KEY` | — (vazio) | Chave do LLM. Sem ela, as perguntas usam o modo extrativo. |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | Endpoint compatível com OpenAI (Groq, Together, OpenRouter, Ollama...). |
| `OPENAI_MODEL` | `gpt-4o-mini` | Modelo do LLM. |
| `OPENAI_VISION_MODEL` | `qwen/qwen3.8-27b` | Modelo de visão do OCR (imagem/PDF escaneado), no mesmo provedor/chave. |
| `EMBEDDING_PROVIDER` | `tfidf` | `tfidf` (padrão, grátis, offline) ou `sentence-transformers` (exige instalar a lib; vetores densos salvos no banco). |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Modelo de embeddings densos, se usar `sentence-transformers`. |

## Migrações (Alembic)

O schema vive em `alembic/versions/` (v2: `0001_criacao_inicial` — users, documents e document_chunks). Em produção o `alembic upgrade head` roda antes da API subir (docker compose e Render já fazem isso).

```bash
alembic upgrade head     # aplica as migrações
alembic revision --autogenerate -m "descricao"   # nova migração após mudar app/models.py
```

Local com SQLite, as tabelas ainda são criadas automaticamente (`create_all`). Se o `app.db` já existia da v1, rode `alembic stamp head` uma vez para marcá-lo como migrado (ou apague o arquivo e rode `alembic upgrade head`).

## Com Docker + PostgreSQL

```bash
docker compose up --build
# API em http://localhost:8000/docs · Postgres em localhost:5432
```

## Deploy gratuito (Render)

Ver `DEPLOY.md` — resumo: conecte o repositório no Render como Blueprint (`render.yaml` cria a API + o PostgreSQL gratuito) e configure `OPENAI_API_KEY` no painel se quiser o modo LLM. **Nunca commite chaves**: use as variáveis de ambiente do Render (ou o `.env` local, que está no `.gitignore`).

## Testes

```bash
python -m pytest -v
# 24 passed
```

## Próximos passos

1. Embeddings densos (`sentence-transformers`) para melhorar a recuperação
2. Validação do build Docker local (`docker compose up --build`)

## Por que este projeto nas candidaturas

Ele responde ao que as vagas pedem ao mesmo tempo: MKdigital (FastAPI, PostgreSQL, OCR/documentos, AI Bookkeeping Assistant), SoftExpert (Python, RAG, agentes de IA), Getronics (Python, FastAPI, Docker) e BIP (REST, bancos de dados, ML/GenAI).
