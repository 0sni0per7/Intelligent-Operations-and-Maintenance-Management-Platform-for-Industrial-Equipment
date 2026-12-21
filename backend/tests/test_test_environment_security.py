from app.core.config import settings
from scripts.run_isolated_tests import build_test_environment


def test_direct_pytest_uses_non_default_test_secrets() -> None:
    assert settings.SECRET_KEY != "changethis"
    assert len(settings.SECRET_KEY.encode()) >= 32
    assert settings.FIRST_SUPERUSER_PASSWORD != "changethis"
    assert len(settings.FIRST_SUPERUSER_PASSWORD.encode()) >= 16


def test_isolated_runner_builds_child_environment_with_test_secrets() -> None:
    env = build_test_environment(
        "postgresql+psycopg://test:test@127.0.0.1:55433/app_test"
    )

    assert env["SECRET_KEY"] != "changethis"
    assert len(env["SECRET_KEY"].encode()) >= 32
    assert env["FIRST_SUPERUSER_PASSWORD"] != "changethis"
    assert len(env["FIRST_SUPERUSER_PASSWORD"].encode()) >= 16
