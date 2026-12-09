"""The migration history must not fork: two heads would make `alembic upgrade head` fail."""

from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

API_ROOT = Path(__file__).resolve().parents[1]


def _script() -> ScriptDirectory:
    config = Config(str(API_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(API_ROOT / "migrations"))
    return ScriptDirectory.from_config(config)


def test_the_migrations_have_exactly_one_head() -> None:
    heads = _script().get_heads()
    assert len(heads) == 1, f"migrations fork, heads: {heads}"


def test_every_migration_is_reachable_from_the_head() -> None:
    script = _script()
    on_the_path = {revision.revision for revision in script.walk_revisions()}
    on_disk = {path.name for path in (API_ROOT / "migrations" / "versions").glob("0*.py")}
    assert len(on_the_path) == len(on_disk)
