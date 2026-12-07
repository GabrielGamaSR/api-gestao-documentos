from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..security import criar_token, hash_senha, verificar_senha

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=schemas.UserOut, status_code=status.HTTP_201_CREATED)
def register(dados: schemas.UserCreate, db: Session = Depends(get_db)):
    if db.query(models.User).filter(models.User.email == dados.email).first():
        raise HTTPException(status_code=400, detail="E-mail já cadastrado")
    user = models.User(nome=dados.nome, email=dados.email, senha_hash=hash_senha(dados.senha))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=schemas.Token)
def login(dados: schemas.Login, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == dados.email).first()
    if not user or not verificar_senha(dados.senha, user.senha_hash):
        raise HTTPException(status_code=401, detail="E-mail ou senha inválidos")
    return {"access_token": criar_token(user.id), "token_type": "bearer"}
