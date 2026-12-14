from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.ayarlar import ayarlar
from app.vt import Temel
import app.modeller  # noqa: F401  tablolarin kayit olmasi icin

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", ayarlar().veritabani_url)
target_metadata = Temel.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=ayarlar().veritabani_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    baglanti_yapilandirmasi = config.get_section(config.config_ini_section, {})
    motor = engine_from_config(
        baglanti_yapilandirmasi, prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    with motor.connect() as baglanti:
        context.configure(connection=baglanti, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
