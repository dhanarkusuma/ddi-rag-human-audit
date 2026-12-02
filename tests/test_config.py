from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from ddi_human_audit.config import AppSettings, load_settings


def test_load_settings_from_dotenv_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RUN", raising=False)
    monkeypatch.delenv("TIMESTAMP_TZ", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "RUN=run_20261201\nTIMESTAMP_TZ=Asia/Jakarta\nALLOW_PARTIAL_SUBMIT=true\n",
        encoding="utf-8",
    )

    settings = load_settings(env_file)
    assert settings.run == "run_20261201"
    assert settings.timestamp_tz == "Asia/Jakarta"
    assert settings.allow_partial_submit is True


@pytest.mark.parametrize(
    "bad_run",
    [
        "",
        "   ",
        "../secret",
        "run/20261201",
        "run\\20261201",
        "-leading_dash",
        "_leading_underscore",
        "run with spaces",
        "a" * 65,
    ],
)
def test_invalid_run_rejected(bad_run: str) -> None:
    with pytest.raises(ValidationError):
        AppSettings(_env_file=None, RUN=bad_run)  # type: ignore[call-arg]


def test_invalid_timezone_rejected() -> None:
    with pytest.raises(ValidationError):
        AppSettings(_env_file=None, RUN="run_20261201", TIMESTAMP_TZ="Mars/Olympus")  # type: ignore[call-arg]


def test_missing_source_csv_raises_actionable_error(tmp_path: Path) -> None:
    settings = AppSettings(
        _env_file=None,  # type: ignore[call-arg]
        RUN="run_missing",
        REPORTS_DIR=tmp_path / "reports",
        OUTPUTS_DIR=tmp_path / "outputs",
    )
    with pytest.raises(FileNotFoundError, match="run_missing"):
        settings.ensure_source_csv_exists()


def test_default_reports_dir_falls_back_to_bundled_data_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When evaluation/ submodule is absent (e.g. Streamlit Cloud), fall back to data/reports/."""
    monkeypatch.chdir(tmp_path)
    bundled_csv = tmp_path / "data" / "reports" / "run_20261201" / "human_audit.csv"
    bundled_csv.parent.mkdir(parents=True, exist_ok=True)
    bundled_csv.write_text("audit_id\nAUDIT_001\n", encoding="utf-8")

    settings = AppSettings(
        _env_file=None,  # type: ignore[call-arg]
        RUN="run_20261201",
    )
    assert settings.ensure_source_csv_exists() == bundled_csv.resolve()


def test_default_reports_dir_prefers_primary_over_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    primary_csv = tmp_path / "evaluation" / "reports" / "run_20261201" / "human_audit.csv"
    primary_csv.parent.mkdir(parents=True, exist_ok=True)
    primary_csv.write_text("audit_id\nAUDIT_001\n", encoding="utf-8")

    bundled_csv = tmp_path / "data" / "reports" / "run_20261201" / "human_audit.csv"
    bundled_csv.parent.mkdir(parents=True, exist_ok=True)
    bundled_csv.write_text("audit_id\nAUDIT_001\n", encoding="utf-8")

    settings = AppSettings(
        _env_file=None,  # type: ignore[call-arg]
        RUN="run_20261201",
    )
    assert settings.ensure_source_csv_exists() == primary_csv.resolve()


def test_custom_reports_dir_does_not_fall_back_to_bundled_data_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    bundled_csv = tmp_path / "data" / "reports" / "run_20261201" / "human_audit.csv"
    bundled_csv.parent.mkdir(parents=True, exist_ok=True)
    bundled_csv.write_text("audit_id\nAUDIT_001\n", encoding="utf-8")

    settings = AppSettings(
        _env_file=None,  # type: ignore[call-arg]
        RUN="run_20261201",
        REPORTS_DIR=tmp_path / "custom_reports",
    )
    with pytest.raises(FileNotFoundError, match="custom_reports"):
        settings.ensure_source_csv_exists()


def test_default_reports_dir_missing_both_mentions_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)
    settings = AppSettings(
        _env_file=None,  # type: ignore[call-arg]
        RUN="run_missing",
    )
    with pytest.raises(FileNotFoundError, match="make sync-audit-data"):
        settings.ensure_source_csv_exists()
