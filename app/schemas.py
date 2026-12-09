from pydantic import BaseModel, ConfigDict, EmailStr


class UserCreate(BaseModel):
    nome: str
    email: EmailStr
    senha: str


class UserOut(BaseModel):
    id: int
    nome: str
    email: EmailStr

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class Login(BaseModel):
    email: EmailStr
    senha: str


class DocumentOut(BaseModel):
    id: int
    nome_arquivo: str
    tipo: str
    valor_total: float | None
    data_documento: str | None
    texto_extraido: str | None

    model_config = ConfigDict(from_attributes=True)


class PerguntaIn(BaseModel):
    pergunta: str


class FonteUsada(BaseModel):
    """Um trecho recuperado que sustentou a resposta (citação da fonte)."""

    documento_id: int
    nome_arquivo: str
    trecho: str
    score: float | None = None


class PerguntaOut(BaseModel):
    resposta: str
    documentos_usados: list[int] = []
    # rag: resposta gerada pelo LLM a partir dos trechos recuperados.
    # extrativo: sem LLM configurado; resposta montada com os trechos.
    # estruturado: pergunta de soma/total respondida com os valores extraídos.
    fonte: str = "rag"
    fontes: list[FonteUsada] = []
