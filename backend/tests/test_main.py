from unittest.mock import patch

from app import main


def test_expected_revision_matches_single_alembic_head() -> None:
    assert main.expected_revision() == "a2b3c4d5e6f7"


def test_ensure_database_ready_skips_migrations_when_at_head() -> None:
    main._migrations_ready = False
    try:
        with (
            patch.object(main.Settings, "is_testing", False),
            patch.object(main, "current_revision", return_value="a2b3c4d5e6f7"),
            patch.object(main, "run_database_migrations") as migrations,
            patch.object(main, "verify_database_readiness") as verify,
        ):
            main.ensure_database_ready()
            migrations.assert_not_called()
            verify.assert_called_once()
            assert main._migrations_ready is True
    finally:
        main._migrations_ready = False
