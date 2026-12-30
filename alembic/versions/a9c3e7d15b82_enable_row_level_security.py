"""enable row-level security on every public table

Supabase exposes the public schema through its REST API, and the publishable
key is meant to be shipped to browsers, so with RLS off anyone holding that key
could read and write every table here (advisor lint rls_disabled_in_public).

RLS is enabled with no policies, which denies the API roles (anon,
authenticated) everything. The app is unaffected: it connects with
DATABASE_URL as the role that owns the tables, and an owner bypasses RLS unless
the table is FORCEd, which this deliberately does not do. Supabase Auth keeps
working because it lives in the auth schema, not here.

Tables are enumerated at upgrade time instead of listed, so alembic_version and
any table created outside Alembic are covered too. A table created by a later
migration starts with RLS off and must enable it in that migration.

Postgres only; the sqlite used for local dev and tests has no RLS.

Revision ID: a9c3e7d15b82
Revises: 3b7e1c9d4a62
Create Date: 2026-12-30 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a9c3e7d15b82"
down_revision: str | Sequence[str] | None = "3b7e1c9d4a62"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# relkind r = ordinary table, p = partitioned table
_PUBLIC_TABLES = sa.text(
    "SELECT c.relname FROM pg_class c "
    "JOIN pg_namespace n ON n.oid = c.relnamespace "
    "WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') "
    "AND c.relrowsecurity = :enabled ORDER BY c.relname"
)


def _set_rls(enabled: bool) -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    verb = "ENABLE" if enabled else "DISABLE"
    quote = bind.dialect.identifier_preparer.quote
    for (name,) in bind.execute(_PUBLIC_TABLES, {"enabled": not enabled}):
        op.execute(f"ALTER TABLE public.{quote(name)} {verb} ROW LEVEL SECURITY")


def upgrade() -> None:
    """Upgrade schema."""
    _set_rls(True)


def downgrade() -> None:
    """Downgrade schema."""
    _set_rls(False)
