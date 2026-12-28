from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool
from app.core.config import settings

_url = settings.DATABASE_URL
_engine_kwargs: dict = {"pool_pre_ping": True}
_connect_args: dict = {}
# sqlite:///:memory: is a new database per connection unless one connection is reused.
if _url.startswith("sqlite"):
    _connect_args["check_same_thread"] = False
    _engine_kwargs["pool_pre_ping"] = False
    if ":memory:" in _url:
        _engine_kwargs["poolclass"] = StaticPool

engine = create_engine(_url, connect_args=_connect_args, **_engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
