
import os
import ssl
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"
CA_CERT_PATH = Path(
    os.getenv(
        "DB_CA_CERT_PATH",
        str(BASE_DIR / "certs" / "ca.pem")
    )
)
load_dotenv(dotenv_path=ENV_FILE)

DB_USER = os.getenv("DB_USER")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT")
DB_NAME = os.getenv("DB_NAME")

if not all([DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME]):
    raise RuntimeError(
        "Missing database environment variables. "
        "Required: DB_USER, DB_PASSWORD, DB_HOST, DB_PORT, DB_NAME"
    )

if CA_CERT_PATH.is_file():
    ssl_context = ssl.create_default_context(cafile=str(CA_CERT_PATH))
else:
    # Render does not keep the CA file. The TiDB CA (ISRG Root X1)
    # is already in the system trust store.
    ssl_context = ssl.create_default_context()

DATABASE_URL = URL.create(
    drivername="mysql+pymysql",
    username=DB_USER,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=int(DB_PORT),
    database=DB_NAME,
)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args={
        "connect_timeout": 10,
        "ssl": ssl_context,
    },
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
