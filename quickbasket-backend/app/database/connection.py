"""
Unified DB connections.

This project merges three existing services that currently use DIFFERENT ORM styles:
- admin:  sync SQLAlchemy (psycopg)  -> app.modules.admin.database
- mobile: sync SQLAlchemy (psycopg)  -> app.modules.mobile.database
- web:    async SQLAlchemy (asyncpg) -> app.modules.web.database

To avoid risky rewrites of working code, we keep the three engines and expose them here.
Use the per-surface dependency (get_db) from the corresponding module.
"""
from app.modules.admin.database import engine as admin_engine, SessionLocal as AdminSessionLocal, get_db as get_admin_db  # noqa
from app.modules.mobile.database import engine as mobile_engine, SessionLocal as MobileSessionLocal, get_db as get_mobile_db  # noqa
from app.modules.web.database import engine as web_engine, AsyncSessionLocal as WebSessionLocal, get_db as get_web_db  # noqa
