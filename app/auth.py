from fastapi import APIRouter, HTTPException, Depends, Request, Form
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from database import get_db
from auth_token import create_access_token
from schemas import UserCreate, UserOut
from models import User
from limiter import limiter

router = APIRouter()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

@router.post("/login")
@limiter.limit("5/minute")
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):

    user = db.query(User).filter(User.username == form_data.username).first()

    if not user or not pwd_context.verify(form_data.password, user.password):
        raise HTTPException(status_code=401, detail="Credenciales incorrectas")

    token = create_access_token(data={"sub": user.username})
    return {"username":user.username, "user_id":user.user_id,"access_token": token, "token_type": "bearer"}


@router.post("/register", response_model=UserOut)
@limiter.limit("3/hour")
def register_user(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    db_user = db.query(User).filter(User.username == username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="El usuario ya existe")

    hashed_pw = pwd_context.hash(password)
    new_user = User(username=username, password=hashed_pw)  # O hashed_password si usas ese campo
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user
