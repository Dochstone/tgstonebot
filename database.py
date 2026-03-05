"""
TG STONE — Управление сессиями базы данных
"""

import logging
from models import build_engine, init_db
from config import DATABASE_URL

logger = logging.getLogger(__name__)

engine = build_engine(DATABASE_URL)
init_db(engine)

from sqlalchemy.orm import sessionmaker
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class ManagedSession:
    """Контекстный менеджер для безопасной работы с сессией БД.
    Автоматически делает commit при успехе и rollback при исключении.
    """
    def __enter__(self):
        self.db = SessionLocal()
        return self.db

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            if exc_type is None:
                self.db.commit()
            else:
                self.db.rollback()
        finally:
            self.db.close()
