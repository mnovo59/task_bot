from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List
import os
from dotenv import load_dotenv

load_dotenv()


class Settings(BaseSettings):
    BOT_TOKEN: str
    ADMIN_IDS_RAW: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def ADMIN_IDS(self) -> List[int]:
        raw = self.ADMIN_IDS_RAW or os.getenv("ADMIN_IDS", "")
        return [int(x.strip()) for x in raw.split(",") if x.strip()]


settings = Settings()
