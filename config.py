from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    # Required: without the database address the application does not start
    database_url: str
    # Required, no default: without a key of at least 32 characters (256 bits for
    # HS256, RFC 7518 §3.2) the application refuses to start
    secret_key: str = Field(min_length=32)
    # Lifetime of an access token in minutes
    access_token_minutes: int = 15
    # Optional: print the SQL that SQLAlchemy sends (only on your own machine)
    sql_echo: bool = False
    # Introspection (GraphiQL docs, type generators); turn off on a closed production API
    graphql_introspection: bool = True


settings = Settings()
