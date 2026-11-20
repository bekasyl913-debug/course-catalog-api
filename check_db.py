from sqlalchemy import text

from db import engine

with engine.connect() as connection:
    print(connection.execute(text("SELECT current_database(), current_user")).one())
    print(connection.execute(text("SHOW server_version")).scalar_one())
