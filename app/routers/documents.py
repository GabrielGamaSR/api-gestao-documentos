import re
from io import BytesIO

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..security import usuario_atual

router = APIRouter(prefix="/documents", tags=["documents"])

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
    if "recibo" in alvo:
        return "recibo"
    if "contrato" in alvo:
        return "contrato"
    return "outro"


def extrair_valor(texto: str) -> float | None:
    # Procura "R$ 1.234,56" ou "total: 1234.56" e devolve o maior valor encontrado.
    valores = []
    for m in re.finditer(r"R\$\s*([\d.,]+)", texto):
        valores.append(float(m.group(1).replace(".", "").replace(",", ".")))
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


@router.post("", response_model=schemas.DocumentOut, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: models.User = Depends(usuario_atual),
):
    conteudo = await file.read()
    texto = extrair_texto(file.filename or "documento", conteudo)
    doc = models.Document(
        user_id=user.id,
        nome_arquivo=file.filename or "documento",
        tipo=classificar(file.filename or "", texto),
        valor_total=extrair_valor(texto),
        texto_extraido=texto[:20000],
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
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


@router.post("/perguntas", response_model=schemas.PerguntaOut)
def perguntar(dados: schemas.PerguntaIn, db: Session = Depends(get_db), user: models.User = Depends(usuario_atual)):
    pergunta = dados.pergunta.lower()
    docs = db.query(models.Document).filter(models.Document.user_id == user.id).all()
    if not docs:
        return {"resposta": "Você ainda não enviou nenhum documento.", "documentos_usados": []}

    # "Quanto foi gasto em novembro?" — soma os valores dos documentos daquele mês.
    # (Versão simples, sem LLM: a busca semântica/RAG é o próximo passo do projeto.)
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
        }

    palavras = [p for p in re.findall(r"\w+", pergunta) if len(p) > 3]
    achados = [d for d in docs if any(p in (d.texto_extraido or "").lower() for p in palavras)]
    if achados:
        d = achados[0]
        return {"resposta": f"Encontrei em '{d.nome_arquivo}': {(d.texto_extraido or '')[:400]}", "documentos_usados": [d.id for d in achados]}
    return {"resposta": "Não encontrei esse assunto nos seus documentos enviados.", "documentos_usados": []}
