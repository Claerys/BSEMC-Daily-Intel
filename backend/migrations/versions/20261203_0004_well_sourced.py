"""Fact status `corroborated` renamed `well_sourced`, to match the label people read (Well-sourced).

Data only: the fact status, the stored briefing items (status and badge text) and the score explanations.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-03 10:30:00
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _rename(old: str, new: str, new_badge: str) -> None:
    op.execute(f"UPDATE fact SET status = '{new}' WHERE status = '{old}'")
    op.execute(
        f"""UPDATE digest_item SET content = content
              || jsonb_build_object('fact_status', '{new}', 'badge', '{new_badge}')
            WHERE content->>'fact_status' = '{old}'"""
    )
    op.execute(
        f"""UPDATE event_score SET explanation = jsonb_set(explanation, '{{evidence}}',
              to_jsonb(regexp_replace(explanation->>'evidence', '^{old}', '{new}')))
            WHERE explanation->>'evidence' LIKE '{old}%'"""
    )


def upgrade() -> None:
    _rename("corroborated", "well_sourced", "Well-sourced")


def downgrade() -> None:
    _rename("well_sourced", "corroborated", "Corroborated")
