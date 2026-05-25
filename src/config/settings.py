from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    NATS_SERVERS: str = "nats://localhost:4222"
    PORT: int = 3007
    LOG_LEVEL: str = "INFO"

    @property
    def nats_server_list(self) -> List[str]:
        return [s.strip() for s in self.NATS_SERVERS.split(",")]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
