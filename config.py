from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    # Required: without the database address the application does not start
    database_url: str
    # Optional: print the SQL that SQLAlchemy sends (only on your own machine)
    sql_echo: bool = False


settings = Settings()
