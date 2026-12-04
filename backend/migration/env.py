import os
import sys
from logging.config import fileConfig

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
)

from alembic import context
from sqlalchemy import create_engine, pool, text

from data_law.infra.database.base import Base
from data_law.infra.database.model.bronze.bronze_process import (  # noqa: F401
    BronzeDataJudExtract,
)
from data_law.infra.database.model.bronze.ingestion_state import (  # noqa: F401
    BronzeDataJudIngestionState,
)
from data_law.infra.database.model.silver.esaj import (  # noqa: F401
    SilverEsajDecision,
    SilverEsajDecisionAnalysis,
    SilverEsajDecisionFoundation,
)
from data_law.infra.database.model.silver.movement import (  # noqa: F401
    SilverDataJudMovement,
)
from data_law.infra.database.model.silver.precedent_direction import (  # noqa: F401
    SilverPrecedentDirection,
)
from data_law.infra.database.model.silver.process import (  # noqa: F401
    SilverDataJudProcess,
)
from data_law.infra.database.model.silver.subject import (  # noqa: F401
    SilverDataJudSubject,
)
from data_law.infra.database.settings import DatabaseSettings

# Alembic exposes the configuration object while it runs this module.
config = context.config

# Keep connection details out of alembic.ini and load them from .env instead.
settings = DatabaseSettings()
database_url = settings.database_url
config.set_main_option("sqlalchemy.url", database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Importing every model above registers its table in this metadata object.
# Alembic uses it to detect model/schema differences with --autogenerate.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Render SQL without opening a connection to the database."""
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        include_schemas=True,
        compare_type=True,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Apply migrations through a short-lived database connection."""
    # Use create_engine directly with the URL resolved from settings/.env
    # to avoid engine_from_config ignoring config.set_main_option changes.
    connectable = create_engine(database_url, poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            compare_type=True,
        )

        with context.begin_transaction():
            connection.execute(text("SET LOCAL lock_timeout = '15s'"))
            connection.execute(text("SET LOCAL statement_timeout = '30min'"))
            connection.execute(
                text("SELECT pg_advisory_xact_lock(hashtext('datalaw:alembic'))")
            )
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
