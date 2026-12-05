"""Runs migrations with a plain synchronous connection; the app itself is async."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app import models  # noqa: F401  (registers the tables on Base.metadata)
from app.config import get_settings
from app.db import Base

# The API runs migrations at its start with its own logging (app/main.py).
if context.config.config_file_name and context.config.attributes.get("configure_logger", True):
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)


def ours(name: str | None, type_: str, parent_names: object) -> bool:
    """LangGraph creates and owns the checkpoint tables (migration 0002)."""
    return not (type_ == "table" and name is not None and name.startswith("checkpoint"))


engine = create_engine(get_settings().database_url, poolclass=pool.NullPool)
with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=True,
        include_name=ours,
    )
    with context.begin_transaction():
        context.run_migrations()
