from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

user = 'root'
password = '2TheProBro3'
host = 'localhost'
database =  'main'

engine = create_engine(f"mysql+mysqlconnector://{user}:{password}@{host}/{database}")
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
