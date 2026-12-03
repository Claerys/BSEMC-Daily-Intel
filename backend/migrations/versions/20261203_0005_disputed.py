"""Fact status `contradicted` renamed `disputed`, to match the label people read (Disputed).

Data only: the fact status, the stored briefing items (status) and the score explanations.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-03 10:40:00
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def _rename(old: str, new: str) -> None:
    op.execute(f"UPDATE fact SET status = '{new}' WHERE status = '{old}'")
    op.execute(
        f"""UPDATE digest_item SET content = content || jsonb_build_object('fact_status', '{new}')
            WHERE content->>'fact_status' = '{old}'"""
    )
    op.execute(
        f"""UPDATE event_score SET explanation = jsonb_set(explanation, '{{evidence}}',
              to_jsonb(regexp_replace(explanation->>'evidence', '^{old}', '{new}')))
            WHERE explanation->>'evidence' LIKE '{old}%'"""
    )


def upgrade() -> None:
    _rename("contradicted", "disputed")


def downgrade() -> None:
    _rename("disputed", "contradicted")
