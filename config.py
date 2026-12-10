from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List
import os
from dotenv import load_dotenv

load_dotenv()


class Settings(BaseSettings):
    BOT_TOKEN: str
    # Сначала читаем как строку, потом сами превращаем в список
    ADMIN_IDS_RAW: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def ADMIN_IDS(self) -> List[int]:
        if not self.ADMIN_IDS_RAW:
            # Если вдруг переменная называется просто ADMIN_IDS
            raw = os.getenv("ADMIN_IDS", "")
        else:
            raw = self.ADMIN_IDS_RAW
        return [int(x.strip()) for x in raw.split(",") if x.strip()]


settings = Settings()