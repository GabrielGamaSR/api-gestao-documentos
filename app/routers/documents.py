import json
import os
import re
from io import BytesIO

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from .. import llm, models, ocr, rag, schemas
from ..database import get_db
from ..security import usuario_atual

router = APIRouter(prefix="/documents", tags=["documents"])

# Tipos aceitos no upload. Imagens e PDFs escaneados passam por OCR
# (modelo de visão, ver app/ocr.py); PDF com texto e TXT são lidos direto.
EXTENSOES_IMAGEM = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
EXTENSOES_ACEITAS = {".pdf", ".txt", *EXTENSOES_IMAGEM}
# Abaixo disso, o PDF é tratado como escaneado (sem texto extraível).
MIN_CARACTERES_PDF = 20

MESES = {
    "janeiro": "01", "fevereiro": "02", "março": "03", "marco": "03",
    "abril": "04", "maio": "05", "junho": "06", "julho": "07",
    "agosto": "08", "setembro": "09", "outubro": "10",
    "novembro": "11", "dezembro": "12",
}


def classificar(nome: str, texto: str) -> str:
    alvo = f"{nome} {texto}".lower()
    if "nota fiscal" in alvo or "nota_fiscal" in alvo or "nfe" in alvo:
        return "nota_fiscal"
    # Comprovantes de maquininha raramente trazem a palavra "recibo"; eles
    # se identificam por expressões como "VALOR VENDA" e "Via do
    # Estabelecimento/Cliente". Sem isso, caíam em "outro" e perguntas como
    # "qual o valor do recibo?" não encontravam o documento.
    if any(
        termo in alvo
        for termo in (
            "recibo",
            "comprovante",
            "valor venda",
            "via do estabelecimento",
            "via do cliente",
            "via estabelecimento",
            "via cliente",
            "paywave",
        )
    ):
        return "recibo"
    if "contrato" in alvo:
        return "contrato"
    return "outro"


def extrair_valor(texto: str) -> float | None:
    # Procura "R$ 1.234,56" ou "total: 1234.56" e devolve o maior valor encontrado.
    valores = []
    for m in re.finditer(r"R\$\s*([\d.,]+)", texto):
        try:
            # rstrip(".,"): o regex captura a pontuação da frase (ex.: "R$ 1.850,00, ..."),
            # que viraria um ponto solto no final e quebraria o float ("1850.00.").
            valores.append(float(m.group(1).rstrip(".,").replace(".", "").replace(",", ".")))
        except ValueError:
            pass
    for m in re.finditer(r"total[:\s]+R?\$?\s*([\d.,]+)", texto, re.IGNORECASE):
        try:
            valores.append(float(m.group(1).replace(".", "").replace(",", ".")))
        except ValueError:
            pass
    return max(valores) if valores else None


def extrair_texto(nome: str, conteudo: bytes) -> str:
    if nome.lower().endswith(".pdf"):
        try:
            from pypdf import PdfReader

            reader = PdfReader(BytesIO(conteudo))
            return "\n".join((p.extract_text() or "") for p in reader.pages)
        except Exception:
            return ""
    try:
        return conteudo.decode("utf-8", errors="ignore")
    except Exception:
        return ""


def indexar_documento(db: Session, doc: models.Document) -> None:
    """Divide o texto extraído em chunks e os salva para o RAG.

    Com embeddings densos, o vetor de cada chunk é calculado e salvo aqui;
    no TF-IDF (padrão) o vetor é calculado na hora da consulta. A indexação
    nunca quebra o upload: qualquer erro é ignorado e os chunks são gerados
    sob demanda na consulta.
    """
    try:
        db.query(models.DocumentChunk).filter(models.DocumentChunk.document_id == doc.id).delete()
        # Metadados entram no texto indexado: termos como "recibo" (o tipo)
        # ou o nome do arquivo passam a encontrar o documento mesmo quando
        # não aparecem no texto extraído/OCR.
        texto_indexado = (
            f"Tipo do documento: {doc.tipo}. Arquivo: {doc.nome_arquivo}. "
            f"{doc.texto_extraido or ''}"
        )
        textos = rag.chunk_text(texto_indexado)
        usar_denso = False
        embedder = None
        if os.getenv("EMBEDDING_PROVIDER", "tfidf").lower() == "sentence-transformers":
            try:
                embedder = rag.SentenceTransformerEmbedder()
                usar_denso = True
            except Exception:
                usar_denso = False
        for i, trecho in enumerate(textos):
            embedding = None
            if usar_denso and embedder is not None:
                embedding = json.dumps(embedder.vetor(trecho))
            db.add(models.DocumentChunk(document_id=doc.id, user_id=doc.user_id, indice=i, texto=trecho, embedding=embedding))
        db.commit()
    except Exception:
        db.rollback()


@router.post("", response_model=schemas.DocumentOut, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: models.User = Depends(usuario_atual),
):
    nome = file.filename or "documento"
    extensao = os.path.splitext(nome)[1].lower()
    if extensao not in EXTENSOES_ACEITAS:
        raise HTTPException(
            status_code=415,
            detail=(
                f"Tipo de arquivo não suportado: {extensao or 'sem extensão'}. "
                "Envie PDF, TXT ou imagem (PNG, JPG, JPEG)."
            ),
        )
    conteudo = await file.read()

    if extensao in EXTENSOES_IMAGEM:
        # Imagem de documento (foto de recibo, nota etc.): texto via OCR.
        if not ocr.ocr_configurado():
            raise HTTPException(
                status_code=422,
                detail=(
                    "OCR não configurado no servidor (defina OPENAI_API_KEY). "
                    "Envie um PDF com texto ou um TXT."
                ),
            )
        texto = ocr.extrair_texto_imagem(conteudo, EXTENSOES_IMAGEM[extensao])
        if not texto:
            raise HTTPException(
                status_code=422,
                detail="Não foi possível ler texto da imagem (OCR). Tente uma imagem mais nítida.",
            )
    elif extensao == ".pdf":
        texto = extrair_texto(nome, conteudo)
        if len(texto.strip()) < MIN_CARACTERES_PDF:
            # PDF escaneado: renderiza as páginas e aplica o mesmo OCR.
            if not ocr.ocr_configurado():
                raise HTTPException(
                    status_code=422,
                    detail=(
                        "Este PDF parece escaneado (sem texto) e o OCR não está "
                        "configurado no servidor (defina OPENAI_API_KEY)."
                    ),
                )
            texto_ocr = ocr.extrair_texto_pdf_escaneado(conteudo)
            if not texto_ocr:
                raise HTTPException(
                    status_code=422,
                    detail="Não foi possível ler texto do PDF escaneado (OCR).",
                )
            texto = texto_ocr
    else:  # .txt
        texto = extrair_texto(nome, conteudo)

    doc = models.Document(
        user_id=user.id,
        nome_arquivo=nome,
        tipo=classificar(nome, texto),
        valor_total=extrair_valor(texto),
        texto_extraido=texto[:20000],
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    indexar_documento(db, doc)
    return doc


@router.get("", response_model=list[schemas.DocumentOut])
def listar_documents(
    tipo: str | None = Query(default=None),
    mes: str | None = Query(default=None, description="Ex.: 2026-11"),
    db: Session = Depends(get_db),
    user: models.User = Depends(usuario_atual),
):
    q = db.query(models.Document).filter(models.Document.user_id == user.id)
    if tipo:
        q = q.filter(models.Document.tipo == tipo)
    if mes:
        q = q.filter(models.Document.data_documento.like(f"{mes}%"))
    return q.order_by(models.Document.id.desc()).all()


@router.get("/{doc_id}", response_model=schemas.DocumentOut)
def obter_document(doc_id: int, db: Session = Depends(get_db), user: models.User = Depends(usuario_atual)):
    doc = db.query(models.Document).filter(models.Document.id == doc_id, models.Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado")
    return doc


@router.delete("/{doc_id}", status_code=204)
def apagar_document(doc_id: int, db: Session = Depends(get_db), user: models.User = Depends(usuario_atual)):
    doc = db.query(models.Document).filter(models.Document.id == doc_id, models.Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado")
    db.delete(doc)
    db.commit()


@router.get("/{doc_id}/resumo")
def resumo_document(doc_id: int, db: Session = Depends(get_db), user: models.User = Depends(usuario_atual)):
    doc = db.query(models.Document).filter(models.Document.id == doc_id, models.Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado")
    trecho = (doc.texto_extraido or "")[:500]
    return {
        "id": doc.id,
        "nome_arquivo": doc.nome_arquivo,
        "tipo": doc.tipo,
        "valor_total": doc.valor_total,
        "resumo": f"{doc.tipo} — {doc.nome_arquivo}. " + (f"Valor total identificado: R$ {doc.valor_total:.2f}. " if doc.valor_total else "") + trecho,
    }


def _fontes_de_documentos(docs: list[models.Document]) -> list[schemas.FonteUsada]:
    return [
        schemas.FonteUsada(
            documento_id=d.id,
            nome_arquivo=d.nome_arquivo,
            trecho=(d.texto_extraido or "")[:300],
        )
        for d in docs
    ]


def _responder_rag(db: Session, user: models.User, pergunta: str, document_id: int | None = None) -> dict:
    """RAG: recupera os trechos relevantes e responde (LLM ou extrativo)."""
    resultados = rag.recuperar(db, user.id, pergunta, document_id=document_id)
    if not resultados:
        return {
            "resposta": "Não encontrei esse assunto nos seus documentos enviados.",
            "documentos_usados": [],
            "fonte": "rag",
            "fontes": [],
        }

    resposta_llm = llm.gerar_resposta(pergunta, resultados)
    if resposta_llm:
        return {
            "resposta": resposta_llm,
            "documentos_usados": sorted({r["documento_id"] for r in resultados}),
            "fonte": "rag",
            "fontes": [schemas.FonteUsada(**r) for r in resultados],
        }

    # Sem LLM configurado (ou LLM indisponível): resposta extrativa, com os
    # trechos recuperados e o nome do documento-fonte de cada um.
    trechos = "\n\n".join(
        f"— {r['nome_arquivo']}: {r['trecho']}" for r in resultados
    )
    return {
        "resposta": (
            "Com base nos seus documentos (resposta extrativa — configure "
            "OPENAI_API_KEY para respostas geradas por LLM):\n\n" + trechos
        ),
        "documentos_usados": sorted({r["documento_id"] for r in resultados}),
        "fonte": "extrativo",
        "fontes": [schemas.FonteUsada(**r) for r in resultados],
    }


def _formatar_reais(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _responder_valor_estruturado(docs: list[models.Document], pergunta_original: str) -> dict | None:
    """Fallback para pergunta de valor quando o RAG não recupera trecho.

    Caso real: comprovante de maquininha cujo OCR não contém a palavra
    "recibo" — a similaridade TF-IDF fica em zero, embora o valor já tenha
    sido extraído no upload. Em vez de "não encontrei", responde com o
    valor estruturado, mas só quando dá para identificar o documento sem
    chute: o tipo citado na pergunta (reclassificando o texto, o que cobre
    documentos antigos salvos como "outro") ou um único documento com valor.
    """
    pergunta = pergunta_original.lower()
    if not any(p in pergunta for p in ("valor", "preço", "preco", "custou", "custa")):
        return None

    tipo_mencionado = None
    if "recibo" in pergunta or "comprovante" in pergunta:
        tipo_mencionado = "recibo"
    elif "nota fiscal" in pergunta or "nfe" in pergunta:
        tipo_mencionado = "nota_fiscal"
    elif "contrato" in pergunta:
        tipo_mencionado = "contrato"

    candidatos = [d for d in docs if d.valor_total is not None]
    if tipo_mencionado:
        candidatos = [
            d for d in candidatos
            if d.tipo == tipo_mencionado
            or classificar(d.nome_arquivo, d.texto_extraido or "") == tipo_mencionado
        ]
    elif len(candidatos) != 1:
        return None
    if not candidatos:
        return None

    if len(candidatos) == 1:
        doc = candidatos[0]
        resposta = f"O valor do documento {doc.nome_arquivo} é {_formatar_reais(doc.valor_total)}."
    else:
        itens = "; ".join(
            f"{d.nome_arquivo}: {_formatar_reais(d.valor_total)}" for d in candidatos
        )
        resposta = f"Encontrei {len(candidatos)} documentos desse tipo: {itens}."
    return {
        "resposta": resposta,
        "documentos_usados": [d.id for d in candidatos],
        "fonte": "estruturado",
        "fontes": _fontes_de_documentos(candidatos),
    }


@router.post("/perguntas", response_model=schemas.PerguntaOut)
def perguntar(dados: schemas.PerguntaIn, db: Session = Depends(get_db), user: models.User = Depends(usuario_atual)):
    pergunta = dados.pergunta.lower()
    docs = db.query(models.Document).filter(models.Document.user_id == user.id).all()
    if not docs:
        return {"resposta": "Você ainda não enviou nenhum documento.", "documentos_usados": []}

    # "Quanto foi gasto em novembro?" — soma dos valores dos documentos do mês.
    # Caminho estruturado: usa os valores já extraídos no upload.
    mes_nome = next((nome for nome in MESES if nome in pergunta), None)
    if any(p in pergunta for p in ["quanto", "gasto", "gastou", "total", "som"]):
        filtrados = docs
        if mes_nome:
            # Sem data_documento preenchida no MVP, filtra por quem cita o mês no texto.
            com_mes = [d for d in docs if mes_nome in (d.texto_extraido or "").lower()]
            if com_mes:
                filtrados = com_mes
        total = sum(d.valor_total or 0 for d in filtrados)
        return {
            "resposta": f"Soma dos valores identificados: R$ {total:.2f}, em {len(filtrados)} documento(s).",
            "documentos_usados": [d.id for d in filtrados],
            "fonte": "estruturado",
            "fontes": _fontes_de_documentos(filtrados),
        }

    resultado = _responder_rag(db, user, dados.pergunta)
    if "não encontrei" in resultado["resposta"].lower():
        # Pergunta de valor sem trecho recuperado: usa o valor estruturado
        # extraído no upload, quando o documento é identificável.
        fallback = _responder_valor_estruturado(docs, dados.pergunta)
        if fallback is not None:
            return fallback
    return resultado


@router.get("/{doc_id}/perguntas", response_model=schemas.PerguntaOut)
def perguntar_sobre_documento(
    doc_id: int,
    pergunta: str = Query(..., description="Pergunta sobre este documento"),
    db: Session = Depends(get_db),
    user: models.User = Depends(usuario_atual),
):
    """Pergunta restrita a um único documento (RAG com os chunks dele)."""
    doc = db.query(models.Document).filter(models.Document.id == doc_id, models.Document.user_id == user.id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Documento não encontrado")
    return _responder_rag(db, user, pergunta, document_id=doc_id)
