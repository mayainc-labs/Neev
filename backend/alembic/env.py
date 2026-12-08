"""Alembic environment. Import every module's models here so that autogenerate sees them."""

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.core.config import get_settings
from app.core.db import Base
from app.modules.accounting import models as accounting_models  # noqa: F401
from app.modules.catalog import models as catalog_models  # noqa: F401
from app.modules.inventory import models as inventory_models  # noqa: F401
from app.modules.logistics import models as logistics_models  # noqa: F401
from app.modules.parties import models as parties_models  # noqa: F401
from app.modules.platform import models as platform_models  # noqa: F401
from app.modules.purchasing import models as purchasing_models  # noqa: F401
from app.posting import models as posting_models  # noqa: F401

config = context.config
# The test suite passes its own database URL in config.attributes["url"].
config.set_main_option("sqlalchemy.url", config.attributes.get("url") or get_settings().database_url)
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
