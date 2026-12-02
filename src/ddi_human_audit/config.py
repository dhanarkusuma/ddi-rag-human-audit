from __future__ import annotations

import re
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

RUN_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class AppSettings(BaseSettings):
    """Typed environment settings for the DDI-RAG Human Audit web application."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    run: str = Field(..., alias="RUN")
    reports_dir: Path = Field(default=Path("evaluation/reports"), alias="REPORTS_DIR")
    outputs_dir: Path = Field(default=Path("./outputs"), alias="OUTPUTS_DIR")
    drafts_enabled: bool = Field(default=True, alias="DRAFTS_ENABLED")
    allow_partial_submit: bool = Field(default=False, alias="ALLOW_PARTIAL_SUBMIT")
    timestamp_tz: str = Field(default="UTC", alias="TIMESTAMP_TZ")
    sanitize_csv_formulas: bool = Field(default=False, alias="SANITIZE_CSV_FORMULAS")
    app_title: str = Field(default="DDI-RAG Human Audit", alias="APP_TITLE")

    @field_validator("run")
    @classmethod
    def _validate_run(cls, value: str) -> str:
        cleaned = value.strip()
        if not RUN_ID_PATTERN.fullmatch(cleaned):
            raise ValueError(
                "RUN must match ^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$ "
                f"(got {value!r}). Path separators and '..' are forbidden."
            )
        return cleaned

    @field_validator("timestamp_tz")
    @classmethod
    def _validate_timezone(cls, value: str) -> str:
        cleaned = value.strip()
        if cleaned.upper() == "UTC":
            return "UTC"
        try:
            ZoneInfo(cleaned)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"Invalid IANA timezone TIMESTAMP_TZ={value!r}") from exc
        return cleaned

    @field_validator("app_title")
    @classmethod
    def _validate_app_title(cls, value: str) -> str:
        cleaned = value.strip()
        return cleaned or "DDI-RAG Human Audit"

    @property
    def source_csv_path(self) -> Path:
        """Resolve and confine the target human_audit.csv path inside reports_dir."""
        base_resolved = self.reports_dir.resolve()
        candidate = (base_resolved / self.run / "human_audit.csv").resolve()
        if not candidate.is_relative_to(base_resolved):
            raise ValueError(
                f"Resolved CSV path {candidate} escapes reports directory {base_resolved}"
            )
        return candidate

    @property
    def drafts_dir(self) -> Path:
        """Directory storing per-reviewer autosaved JSON drafts."""
        return self.outputs_dir / ".drafts"

    def ensure_source_csv_exists(self) -> Path:
        """Return resolved source CSV path or raise FileNotFoundError with actionable help."""
        csv_path = self.source_csv_path
        if not csv_path.is_file():
            raise FileNotFoundError(
                f"Source audit CSV not found at '{csv_path}' for RUN='{self.run}'. "
                "Verify RUN in .env or generate it via `make audit-export`."
            )
        return csv_path


def load_settings(env_file: Path | str | None = ".env") -> AppSettings:
    """Load and validate application settings from environment / .env file."""
    if env_file is None:
        return AppSettings(_env_file=None)  # type: ignore[call-arg]
    return AppSettings(_env_file=env_file)  # type: ignore[call-arg]
