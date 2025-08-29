from sqlalchemy.orm import Session
from database import SessionLocal
from models import User
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_all_passwords():
    db: Session = SessionLocal()
    users = db.query(User).all()
    users.sort(key=lambda u: u.username)

    for user in users:
        if not user.password.startswith("$2b$"):
            hashed = pwd_context.hash(user.password)
            user.password = hashed
            print(f"Hasheada contraseña para usuario {user.username}")

    db.commit()
    db.close()

if __name__ == "__main__":
    hash_all_passwords()
