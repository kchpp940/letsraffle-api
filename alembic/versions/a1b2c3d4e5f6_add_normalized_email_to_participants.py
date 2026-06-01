"""add_normalized_email_to_participants

Revision ID: a1b2c3d4e5f6
Revises: f72ae675548e
Create Date: 2026-06-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


revision = 'a1b2c3d4e5f6'
down_revision = 'f72ae675548e'
branch_labels = None
depends_on = None


class DuplicateEmailDataError(Exception):
    """Raised when historical duplicate email data is found in completed draws."""
    pass


def upgrade() -> None:
    conn = op.get_bind()

    op.add_column('participants', sa.Column('normalized_email', sa.String(length=255), nullable=True))

    op.execute(
        "UPDATE participants SET normalized_email = LOWER(TRIM(email))"
    )

    _handle_duplicate_participants(conn)

    op.alter_column('participants', 'normalized_email', nullable=False)

    op.create_unique_constraint(
        'uq_draw_normalized_email',
        'participants',
        ['draw_id', 'normalized_email']
    )


def _handle_duplicate_participants(conn) -> None:
    """
    Handle duplicate participants before applying unique constraint.

    Strategy:
    1. Find all (draw_id, normalized_email) groups with duplicate participants.
    2. For completed/cancelled draws: raise an explicit error with full detail
       so the operator can manually resolve before proceeding.
    3. For active/in_progress draws (no results yet): safely merge by keeping
       the earliest participant (smallest id) and deleting the rest.
    """
    duplicate_groups = conn.execute(text("""
        SELECT draw_id, normalized_email, MIN(id) as keep_id, COUNT(*) as cnt
        FROM participants
        WHERE normalized_email IS NOT NULL
        GROUP BY draw_id, normalized_email
        HAVING COUNT(*) > 1
    """)).fetchall()

    if not duplicate_groups:
        return

    completed_conflicts = []
    mergeable_delete_ids = []

    for group in duplicate_groups:
        draw_id, normalized_email, keep_id, count = group

        participant_ids = conn.execute(text("""
            SELECT id FROM participants
            WHERE draw_id = :draw_id
              AND normalized_email = :normalized_email
            ORDER BY id
        """), {
            "draw_id": draw_id,
            "normalized_email": normalized_email,
        }).fetchall()
        pid_list = [row[0] for row in participant_ids]

        draw_status = conn.execute(text(
            "SELECT status FROM draws WHERE id = :draw_id"
        ), {"draw_id": draw_id}).scalar()

        has_results = conn.execute(text("""
            SELECT COUNT(*) FROM draw_results
            WHERE draw_id = :draw_id
        """), {"draw_id": draw_id}).scalar() > 0

        if draw_status in ('completed', 'cancelled') or has_results:
            completed_conflicts.append({
                "draw_id": draw_id,
                "draw_status": draw_status,
                "normalized_email": normalized_email,
                "participant_ids": pid_list,
                "duplicate_count": count,
            })
        else:
            delete_ids = [pid for pid in pid_list if pid != keep_id]
            mergeable_delete_ids.extend(delete_ids)

    if completed_conflicts:
        lines = [
            "Cannot apply unique constraint: duplicate emails found in completed/cancelled draws.",
            "These must be resolved manually before the migration can proceed.",
            "",
        ]
        for c in completed_conflicts:
            lines.append(
                f"  draw_id={c['draw_id']} status={c['draw_status']} "
                f"normalized_email={c['normalized_email']} "
                f"participant_ids={c['participant_ids']} "
                f"duplicate_count={c['duplicate_count']}"
            )
        lines.append("")
        lines.append(
            "Resolve by updating or removing duplicate participants in the draws above, "
            "then re-run the migration."
        )
        raise DuplicateEmailDataError("\n".join(lines))

    if mergeable_delete_ids:
        placeholders = ', '.join(':' + str(i) for i in range(len(mergeable_delete_ids)))
        params = {str(i): pid for i, pid in enumerate(mergeable_delete_ids)}

        conn.execute(text(f"""
            DELETE FROM draw_results
            WHERE giver_participant_id IN ({placeholders})
               OR receiver_participant_id IN ({placeholders})
        """), params)

        conn.execute(text(f"""
            DELETE FROM participants
            WHERE id IN ({placeholders})
        """), params)


def downgrade() -> None:
    op.drop_constraint('uq_draw_normalized_email', 'participants', type_='unique')
    op.drop_column('participants', 'normalized_email')
