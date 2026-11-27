"""SRS v0.2.2 §5 (FR-AUTH-01/04): app_user (local identity) + revoked_token
(jti denylist for refresh rotation and logout).

Idempotent by inspection (CREATE TABLE IF NOT EXISTS).
"""

from alembic import op
from sqlalchemy import text

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS app_user (
                user_id      varchar(64)  PRIMARY KEY,
                username     varchar(64)  NOT NULL UNIQUE,
                password_hash text        NOT NULL,
                pid          varchar(64)  NOT NULL REFERENCES person(pid),
                role         varchar(16)  NOT NULL,
                is_active    boolean      NOT NULL DEFAULT true,
                created_at   timestamptz  NOT NULL DEFAULT now(),
                last_login_at timestamptz
            )
            """
        )
    )
    op.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS revoked_token (
                jti        varchar(64)  PRIMARY KEY,
                revoked_at timestamptz  NOT NULL DEFAULT now(),
                expires_at timestamptz  NOT NULL
            )
            """
        )
    )


def downgrade() -> None:
    op.execute(text("DROP TABLE IF EXISTS revoked_token"))
    op.execute(text("DROP TABLE IF EXISTS app_user"))
