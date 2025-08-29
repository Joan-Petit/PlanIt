from fastapi import APIRouter, Depends, HTTPException, Request, Form
from sqlalchemy.orm import Session
from database import get_db
from models import User, PlaceSeen
from dependencies import get_current_user
from limiter import limiter
from datetime import datetime

router = APIRouter()

@router.post("/rate")
@limiter.limit("5/minute")
def route_generator(
    request: Request,
    place_id: int = Form(...),
    rating: float = Form(...),
    current_username: str = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    
    # Validar usuario
    user = db.query(User).filter(User.username == current_username).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    
    new_rate = PlaceSeen(
        user_id=user.user_id,
        place_id=place_id,
        date=datetime.now(),
        rating=rating
    )

    try:
        db.add(new_rate)
        db.commit()
        return {"response":True}
    except Exception as e:
        db.rollback()
        print(f"Error al guardar rating: {e}")
        return {"response":False}
