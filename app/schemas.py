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


class PerguntaOut(BaseModel):
    resposta: str
    documentos_usados: list[int] = []
