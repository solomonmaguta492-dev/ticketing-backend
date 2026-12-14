from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str = "sqlite:///./tiketihub.db"
    SECRET_KEY: str = "change-me"
    MOCK_MODE: bool = False
    ADMIN_EMAIL: str = ""
    ADMIN_PASSWORD: str = ""



settings = Settings()
