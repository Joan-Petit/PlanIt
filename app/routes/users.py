from fastapi import APIRouter, Depends
from dependencies import get_current_user

router = APIRouter()

@router.get("/me")
def get_me(current_user: str = Depends(get_current_user)):
    return {"message": f"Hola {current_user}, esta es información protegida."}

    # MOSTRAR INFO DE USURI
    # CANTITAT DE CIUTATS VISITADES
    # CANTITAT DE LLOCS VISITATS
    # MITJA DE DIES D'ESTADA A CIUTAT
    # RATING MITJA
    #...
