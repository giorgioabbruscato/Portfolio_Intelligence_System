"""§29 docs Verifica: HITL broker sync + credential placeholders."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_env_example_broker_placeholders_have_no_secrets() -> None:
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "BROKER_PROVIDER=fake" in env
    for key in (
        "BROKER_API_KEY",
        "BROKER_API_SECRET",
        "BROKER_BASE_URL",
        "BROKER_ACCOUNT_ID",
    ):
        assert f"{key}=" in env
        for line in env.splitlines():
            if line.startswith(f"{key}="):
                assert line.split("=", 1)[1].strip() == "", f"non-empty placeholder: {line}"


def test_readme_and_user_guide_document_preview_confirm_flow() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    guide = (ROOT / "docs" / "user-guide.md").read_text(encoding="utf-8")
    assert "/brokers/sync/preview" in readme
    assert "/brokers/sync/confirm" in readme
    assert "place_order" not in readme.lower()
    assert "preview" in guide.lower()
    assert "confirm" in guide.lower()
    assert "/brokers/sync/preview" in guide or "POST /brokers/sync" in guide
    assert "BROKER_API_KEY" in guide or "BROKER_PROVIDER" in guide
    assert "place_order" not in guide.lower()


def test_configuration_documents_broker_credentials() -> None:
    config = (ROOT / "docs" / "configuration.md").read_text(encoding="utf-8")
    assert "BROKER_PROVIDER" in config
    assert "broker_provider" in config
    assert "BROKER_API_KEY" in config
    assert "broker_api_key" in config
    assert "preview" in config.lower()
    assert "confirm" in config.lower()
    assert "place_order" not in config.lower()
    assert "400" in config
    assert "unsupported" in config.lower()
    # §28 alignment still required by ownership/auth docs tests
    assert "PIS_MULTI_USER" in config
