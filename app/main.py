from fastapi import FastAPI
from auth import router as auth_router
from routes import users, recomendations, route_generator, rate
import uvicorn
from slowapi.errors import RateLimitExceeded
from limiter import limiter
from slowapi.middleware import SlowAPIMiddleware
from slowapi.extension import _rate_limit_exceeded_handler


app = FastAPI()

# RATE LIMITER
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

# RUTAS ENDPOINTS
app.include_router(auth_router)
app.include_router(users.router)
app.include_router(recomendations.router)
app.include_router(route_generator.router)
app.include_router(rate.router)



if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)