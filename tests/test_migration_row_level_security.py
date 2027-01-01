"""Every table created after the RLS migration must enable row-level security.

Supabase serves the public schema over its REST API, so a table with RLS off is
readable and writable by anyone holding the publishable key. Migration
a9c3e7d15b82 enables RLS on the tables that existed when it ran; it enumerates
them at upgrade time, so it cannot cover a table a later migration creates. That
later migration has to enable RLS itself, and nothing else checks that it did.

SQLite, which the test suite runs on, has no RLS, so this reads the migration
files instead: a migration that creates a table, and is not an ancestor of the
RLS migration, must contain `ALTER TABLE ... ENABLE ROW LEVEL SECURITY` in its
upgrade().
"""

import ast
import re
from dataclasses import dataclass
from pathlib import Path

from app.config import PROJECT_ROOT

VERSIONS = PROJECT_ROOT / "alembic" / "versions"
RLS_REVISION = "a9c3e7d15b82"
BASELINE_FILE = "57d3bfee129a_baseline_schema.py"

ENABLES_RLS = re.compile(
    r"ALTER\s+TABLE\s+\S+\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY", re.IGNORECASE
)
CREATES_TABLE_SQL = re.compile(r"\bCREATE\s+TABLE\b", re.IGNORECASE)


@dataclass(frozen=True)
class Migration:
    name: str
    revision: str
    down_revisions: tuple[str, ...]
    creates_table: bool
    enables_rls: bool


def _down_revisions(value) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    return tuple(value)


def _creates_table(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "create_table"
        ):
            return True
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and CREATES_TABLE_SQL.search(node.value)
        ):
            return True
    return False


def _upgrade_source(source: str, tree: ast.Module) -> str:
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "upgrade":
            return ast.get_source_segment(source, node) or ""
    return ""


def scan_migrations(versions: Path = VERSIONS) -> list[Migration]:
    migrations = []
    for path in sorted(versions.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        ids = {}
        for node in tree.body:
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                if node.target.id in ("revision", "down_revision"):
                    ids[node.target.id] = ast.literal_eval(node.value)
        migrations.append(
            Migration(
                name=path.name,
                revision=ids["revision"],
                down_revisions=_down_revisions(ids["down_revision"]),
                creates_table=_creates_table(tree),
                enables_rls=bool(ENABLES_RLS.search(_upgrade_source(source, tree))),
            )
        )
    return migrations


def offending_migrations(
    migrations: list[Migration], rls_revision: str = RLS_REVISION
) -> list[str]:
    """Migrations that create a table without RLS and run after the RLS migration."""
    by_revision = {m.revision: m for m in migrations}
    covered = set()
    pending = [rls_revision]
    while pending:
        revision = pending.pop()
        if revision in covered or revision not in by_revision:
            continue
        covered.add(revision)
        pending.extend(by_revision[revision].down_revisions)
    return [
        m.name
        for m in migrations
        if m.creates_table and not m.enables_rls and m.revision not in covered
    ]


def test_every_table_created_after_the_rls_migration_enables_rls():
    assert offending_migrations(scan_migrations()) == []


def test_the_scanner_sees_the_tables_the_baseline_creates():
    # Without this the check above could pass by finding nothing at all.
    by_name = {m.name: m for m in scan_migrations()}
    assert by_name[BASELINE_FILE].creates_table
    assert RLS_REVISION in {m.revision for m in by_name.values()}


RLS_MIGRATION_TEXT = '''"""enable row-level security"""

import sqlalchemy as sa

from alembic import op

revision: str = "{revision}"
down_revision: str | Sequence[str] | None = {down}


def upgrade() -> None:
    {upgrade_body}


def downgrade() -> None:
    pass
'''

CREATE_BODY = (
    """op.create_table("notes", sa.Column("id", sa.Integer(), primary_key=True))"""
)
CREATE_WITH_RLS_BODY = (
    CREATE_BODY + '\n    op.execute("ALTER TABLE notes ENABLE ROW LEVEL SECURITY")'
)


def _write(
    directory: Path, name: str, revision: str, down: str | None, body: str
) -> None:
    text = RLS_MIGRATION_TEXT.format(
        revision=revision, down=repr(down), upgrade_body=body
    )
    (directory / name).write_text(text, encoding="utf-8")


def test_a_later_table_without_rls_is_reported(tmp_path):
    _write(tmp_path, "1_rls.py", RLS_REVISION, None, "pass")
    _write(tmp_path, "2_notes.py", "bbbbbbbbbbbb", RLS_REVISION, CREATE_BODY)

    assert offending_migrations(scan_migrations(tmp_path)) == ["2_notes.py"]


def test_a_later_table_that_enables_rls_passes(tmp_path):
    _write(tmp_path, "1_rls.py", RLS_REVISION, None, "pass")
    _write(tmp_path, "2_notes.py", "bbbbbbbbbbbb", RLS_REVISION, CREATE_WITH_RLS_BODY)

    assert offending_migrations(scan_migrations(tmp_path)) == []


def test_a_table_created_before_the_rls_migration_is_covered(tmp_path):
    _write(tmp_path, "1_notes.py", "aaaaaaaaaaaa", None, CREATE_BODY)
    _write(tmp_path, "2_rls.py", RLS_REVISION, "aaaaaaaaaaaa", "pass")

    assert offending_migrations(scan_migrations(tmp_path)) == []


def test_enabling_rls_in_downgrade_does_not_count(tmp_path):
    # downgrade() reverses upgrade(); only upgrade() leaves RLS on for the table.
    _write(tmp_path, "1_rls.py", RLS_REVISION, None, "pass")
    text = RLS_MIGRATION_TEXT.format(
        revision="bbbbbbbbbbbb", down=repr(RLS_REVISION), upgrade_body=CREATE_BODY
    ).replace(
        "def downgrade() -> None:\n    pass",
        "def downgrade() -> None:\n"
        '    op.execute("ALTER TABLE notes ENABLE ROW LEVEL SECURITY")',
    )
    (tmp_path / "2_notes.py").write_text(text, encoding="utf-8")

    assert offending_migrations(scan_migrations(tmp_path)) == ["2_notes.py"]
