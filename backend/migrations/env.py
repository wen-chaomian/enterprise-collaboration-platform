from alembic import context
from sqlalchemy import create_engine, pool
config = context.config
if context.is_offline_mode():
    raise RuntimeError("Migration requires a database connection")
connection = config.attributes.get("connection")
if connection is not None:
    context.configure(connection=connection)
    with context.begin_transaction(): context.run_migrations()
else:
    engine = create_engine(config.get_main_option("sqlalchemy.url"), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction(): context.run_migrations()
