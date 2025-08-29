from slowapi import Limiter
from slowapi.util import get_remote_address
from fastapi import Request
from jose import jwt, JWTError
from auth_token import SECRET_KEY, ALGORITHM

def user_id_key_func(request: Request):
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        return get_remote_address(request)  # fallback a IP

    try:
        scheme, token = auth_header.split()
        if scheme.lower() != "bearer":
            return get_remote_address(request)

        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")  # o 'user_id', depende de cómo lo codificas
        return str(user_id) if user_id else get_remote_address(request)

    except (JWTError, ValueError):
        return get_remote_address(request)


limiter = Limiter(key_func=user_id_key_func)