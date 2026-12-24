import pytest


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Every test gets its own SQLite file and a clean LLM/provider environment."""
    monkeypatch.setenv("MARKETMIND_DB", str(tmp_path / "test.db"))
    for var in ("OPENAI_MODEL", "MARKETMIND_MODEL_RESEARCH", "MARKETMIND_MODEL_ANALYST",
                "MARKETMIND_MODEL_WRITER", "MARKETMIND_MODEL_TUTOR", "MARKETMIND_LLM_PROVIDER",
                "MARKETMIND_MONTHLY_BUDGET_USD", "MARKETMIND_DATA_PROVIDERS"):
        monkeypatch.delenv(var, raising=False)
