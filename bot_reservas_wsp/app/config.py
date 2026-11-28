from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    database_url: str = "sqlite:///./agenda.db"
    waha_url: str = "http://127.0.0.1:3000"
    waha_session: str = "default"

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()