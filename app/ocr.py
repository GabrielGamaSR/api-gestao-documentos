"""OCR de imagens e PDFs escaneados via modelo de visão.

O deploy roda no plano gratuito do Render, sem binários de sistema
garantidos (nada de Tesseract/Poppler). Por isso o OCR usa um modelo de
visão pela mesma API compatível com OpenAI já configurada para o RAG
(``OPENAI_API_KEY`` / ``OPENAI_BASE_URL``), só trocando o modelo:

- ``OPENAI_VISION_MODEL``: padrão ``meta-llama/llama-4-scout-17b-16e-instruct``
  (Llama 4 Scout na Groq; aceita imagem em base64 no formato ``image_url``,
  até 5 imagens por requisição e 4 MB em base64 por imagem).

Para PDF escaneado, as páginas são renderizadas como imagem com
``pypdfium2`` (wheel com o PDFium embutido, sem dependência de sistema) e
passam pelo mesmo OCR, com limite de páginas por documento.

Sem ``OPENAI_API_KEY`` ou em qualquer falha, as funções devolvem ``None`` e
quem chama responde com um erro claro (422) — nunca HTTP 500.
"""
import base64
import logging
import os
from io import BytesIO

from . import llm

logger = logging.getLogger(__name__)

MODELO_VISAO_PADRAO = "meta-llama/llama-4-scout-17b-16e-instruct"
MAX_PAGINAS_PDF = 5
# A Groq aceita até 4 MB em base64 por imagem (~3 MB de arquivo).
MAX_BYTES_IMAGEM = 3 * 1024 * 1024

PROMPT_OCR = (
    "Transcreva TODO o texto visível nesta imagem de documento, exatamente "
    "como está escrito, mantendo valores, datas, nomes e quebras de linha. "
    "Não resuma, não comente e não invente nada. Se não houver texto "
    "legível, responda apenas: SEM TEXTO"
)


def ocr_configurado() -> bool:
    """OCR precisa da mesma chave do LLM (modelo de visão do provedor)."""
    return bool(os.getenv("OPENAI_API_KEY"))


def _preparar_imagem(conteudo: bytes, mime: str) -> tuple[bytes, str] | None:
    """Garante que a imagem caiba no limite do provedor.

    Imagens grandes são reduzidas (máx. 2048 px no maior lado) e
    recomprimidas como JPEG com Pillow. Devolve None se não der para
    preparar (arquivo inválido ou grande demais sem Pillow).
    """
    if len(conteudo) <= MAX_BYTES_IMAGEM:
        return conteudo, mime
    try:
        from PIL import Image

        imagem = Image.open(BytesIO(conteudo)).convert("RGB")
        imagem.thumbnail((2048, 2048))
        buffer = BytesIO()
        imagem.save(buffer, format="JPEG", quality=85)
        dados = buffer.getvalue()
        if len(dados) <= MAX_BYTES_IMAGEM:
            return dados, "image/jpeg"
    except Exception as exc:
        logger.warning("Não foi possível reduzir a imagem para OCR (%s).", exc)
    return None


def extrair_texto_imagem(conteudo: bytes, mime: str) -> str | None:
    """OCR de uma imagem (PNG/JPG). Devolve o texto ou None se falhar."""
    if not ocr_configurado():
        return None
    preparada = _preparar_imagem(conteudo, mime)
    if preparada is None:
        return None
    dados, mime_final = preparada
    data_uri = f"data:{mime_final};base64,{base64.b64encode(dados).decode()}"
    mensagens = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": PROMPT_OCR},
                {"type": "image_url", "image_url": {"url": data_uri}},
            ],
        }
    ]
    modelo = os.getenv("OPENAI_VISION_MODEL", MODELO_VISAO_PADRAO)
    texto = llm.chat_completion(mensagens, timeout=60.0, modelo=modelo)
    if not texto or texto.strip().upper() == "SEM TEXTO":
        return None
    return texto.strip()


def renderizar_paginas_pdf(conteudo: bytes, max_paginas: int = MAX_PAGINAS_PDF) -> list[bytes]:
    """Renderiza as primeiras páginas do PDF como PNG (pypdfium2).

    Devolve lista vazia se o PDF for inválido ou a biblioteca não estiver
    disponível — quem chama trata como OCR indisponível.
    """
    try:
        import pypdfium2 as pdfium

        pdf = pdfium.PdfDocument(conteudo)
        paginas = []
        for indice in range(min(len(pdf), max_paginas)):
            # scale=2 ≈ 144 dpi: legível para OCR sem estourar o limite de tamanho.
            bitmap = pdf[indice].render(scale=2)
            buffer = BytesIO()
            bitmap.to_pil().convert("RGB").save(buffer, format="PNG")
            paginas.append(buffer.getvalue())
        return paginas
    except Exception as exc:
        logger.warning("Não foi possível renderizar o PDF para OCR (%s).", exc)
        return []


def extrair_texto_pdf_escaneado(conteudo: bytes) -> str | None:
    """OCR das páginas de um PDF sem texto extraível. None se falhar."""
    if not ocr_configurado():
        return None
    textos = []
    for pagina_png in renderizar_paginas_pdf(conteudo):
        texto = extrair_texto_imagem(pagina_png, "image/png")
        if texto:
            textos.append(texto)
    return "\n\n".join(textos) if textos else None
