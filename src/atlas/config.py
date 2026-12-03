"""Explicit permissions and bounded defaults."""

import os
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ATLAS_", env_file=os.getenv("ATLAS_CONFIG_FILE", ".env"), extra="ignore"
    )

    llm_provider: str = "fixture"
    model: str = "gpt-4o-mini"
    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = "https://api.openai.com/v1"
    github_token: SecretStr = SecretStr("")
    allowed_repos: list[str] = Field(default_factory=list)
    allowed_local_roots: list[Path] = Field(default_factory=lambda: [Path.cwd()])
    cloud_enabled: bool = False
    cloud_repository: str = ""
    cloud_control_token: SecretStr = SecretStr("")
    cloud_password_hash: SecretStr = SecretStr("")
    sandbox_image: str = "atlas-sandbox:0.1"
    runs_dir: Path = Path("runs")
    max_hypotheses: int = Field(default=6, ge=1, le=30)
    max_tool_calls: int = Field(default=60, ge=1, le=500)
    max_tokens: int = Field(default=60000, ge=1)
    max_seconds: float = Field(default=300, gt=0)
    tool_timeout: float = Field(default=25, gt=0, le=120)
    llm_max_output_tokens: int = Field(default=4096, ge=64, le=16384)
    groq_max_output_tokens: int = Field(default=768, ge=64, le=16384)
    llm_timeout: float = Field(default=45, gt=0, le=120)
    max_diff_chars: int = Field(default=60000, ge=100)
    max_file_bytes: int = Field(default=200000, ge=100)

    def check_repo(self, repo: str) -> None:
        if repo.casefold() not in {item.casefold() for item in self.allowed_repos}:
            raise PermissionError(f"Repository {repo!r} is not in ATLAS_ALLOWED_REPOS")

    def check_local(self, path: Path) -> Path:
        resolved = path.resolve(strict=True)
        if not any(resolved.is_relative_to(root.resolve()) for root in self.allowed_local_roots):
            raise PermissionError(f"Repository {resolved} is outside ATLAS_ALLOWED_LOCAL_ROOTS")
        return resolved
