"""
Celery Tasks for Draw Operations

Handles asynchronous draw processing.
"""

import logging
from typing import Dict, Any, List
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import and_
from app.celery_app import app
from app.models.database import SessionLocal
from app.services.draw_service import DrawService
from app.services.email_service import EmailService
from app.models.draw import Draw, DrawResult, DrawStatus, Language, Participant
from app.core.exceptions import (
    DrawServiceException,
    InsufficientParticipantsError,
    DrawAlreadyCompletedError,
    DrawAlreadyInProgressError,
    DrawNotFoundError
)

logger = logging.getLogger(__name__)


@app.task(bind=True, name='execute_scheduled_draw_task')
def execute_scheduled_draw_task(self) -> Dict[str, Any]:
    """
    Execute scheduled draws (runs periodically via Celery Beat every hour).

    Finds draws that have a scheduled draw_date that has arrived and are in ACTIVE status.
    Processes each draw asynchronously. Log messages are based on draw language (TR/EN).

    Note: draw_date is already stored in UTC in the database, so we compare directly with UTC.

    Returns:
        Dict with status, message, and execution details
    """
    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        scheduled_draws = db.query(Draw).filter(
            and_(
                Draw.draw_date.isnot(None),
                Draw.draw_date <= now,
                Draw.status == DrawStatus.ACTIVE.value
            )
        ).all()

        if not scheduled_draws:
            db.close()
            return {
                "status": "success",
                "message": "No scheduled draws to execute",
                "draws_processed": 0
            }

        processed_draws = []
        skipped_draws = []

        for draw in scheduled_draws:
            locked_draw = db.query(Draw).filter(
                Draw.id == draw.id
            ).with_for_update().first()

            if not locked_draw or locked_draw.status != DrawStatus.ACTIVE.value:
                skipped_draws.append({
                    "draw_id": draw.id,
                    "reason": "status_changed",
                    "current_status": locked_draw.status if locked_draw else None
                })
                continue

            participant_count = db.query(Participant).filter(
                Participant.draw_id == locked_draw.id
            ).count()

            if participant_count < 3:
                skipped_draws.append({
                    "draw_id": locked_draw.id,
                    "reason": "insufficient_participants",
                    "participant_count": participant_count
                })
                continue

            locked_draw.status = DrawStatus.IN_PROGRESS.value
            db.commit()

            process_draw.delay(locked_draw.id)

            processed_draws.append({
                "draw_id": locked_draw.id,
                "draw_date": locked_draw.draw_date.isoformat() if locked_draw.draw_date else None,
                "language": locked_draw.language
            })

        logger.info(
            f"execute_scheduled_draw_task: time={now.isoformat()}, "
            f"processed={len(processed_draws)}, "
            f"skipped={len(skipped_draws)}, "
            f"draw_ids={[d['draw_id'] for d in processed_draws]}"
        )

        return {
            "status": "success",
            "message": f"Processed {len(processed_draws)} draws, skipped {len(skipped_draws)}",
            "draws_processed": len(processed_draws),
            "draws_skipped": len(skipped_draws),
            "processed_draws": processed_draws,
            "skipped_draws": skipped_draws
        }

    except Exception as e:
        logger.error(f'Unexpected error in execute_scheduled_draw_task: {str(e)}', exc_info=True)
        return {
            "status": "error",
            "message": f"Error executing scheduled draws: {str(e)}",
            "draws_processed": 0
        }
    finally:
        db.close()


@app.task(bind=True, name='process_draw')
def process_draw(self, draw_id: int) -> Dict[str, Any]:
    """
    Process draw execution — resumable, idempotent pipeline.

    Phase 1 (Execute):
      - Lock draw row, verify status
      - If COMPLETED → return immediately (no re-execution, no re-emailing)
      - If IN_PROGRESS + existing results → skip to Phase 2 (resume email sending)
      - If IN_PROGRESS + no results → run DrawService.execute_draw → commit results

    Phase 2 (Send emails):
      - Only send to participants where email_sent_at IS NULL
      - Mark email_sent_at per participant (immediate commit)
      - Only set COMPLETED after ALL participants have email_sent_at set

    Critical guarantees:
    - COMPLETED draws: never touch (protects historical NULL email_sent_at)
    - IN_PROGRESS + results: resume sending until all emails done
    - COMPLETED only when all emails are done
    - Results committed independently of email status

    Args:
        draw_id: ID of the draw to process

    Returns:
        Dict with status, message, and execution details
    """
    logger.info(f'process_draw started for draw_id={draw_id}')

    db = SessionLocal()

    try:
        draw = db.query(Draw).filter(Draw.id == draw_id).with_for_update().first()

        if not draw:
            return _handle_error(db, draw_id, "not_found", f"Draw {draw_id} not found", logger.error)

        if draw.status == DrawStatus.COMPLETED.value:
            logger.info(f'Draw already completed, skipping: draw_id={draw_id}')
            draw_results = db.query(DrawResult).filter(DrawResult.draw_id == draw_id).all()
            return {
                "status": "success",
                "message": f"Draw {draw_id} already completed (no re-emailing)",
                "matches_created": len(draw_results),
                "emails_sent": 0,
                "emails_skipped": 0,
                "emails_failed": 0,
                "emails_total": 0,
                "note": "Emails not re-sent for already-completed draw"
            }

        if draw.status != DrawStatus.IN_PROGRESS.value:
            logger.warning(f'Draw not in processable state: draw_id={draw_id}, status={draw.status}')
            return {
                "status": "error",
                "error_type": "invalid_status",
                "message": f"Draw {draw_id} is in '{draw.status}' status, expected 'in_progress'"
            }

        existing_results = db.query(DrawResult).filter(DrawResult.draw_id == draw_id).all()

        if existing_results:
            logger.info(
                f'Draw results already exist ({len(existing_results)} matches), '
                f'resuming email phase: draw_id={draw_id}'
            )
            results = existing_results
        else:
            service = DrawService(db)
            results = service.execute_draw(draw_id)
            db.commit()
            logger.info(f'Draw executed: draw_id={draw_id}, matches_created={len(results)}')

        email_summary = _send_draw_result_emails(db, draw_id, results)

        all_emails_sent = (
            email_summary.get("emails_failed", 0) == 0 and
            email_summary.get("emails_total", 0) > 0
        )

        if all_emails_sent:
            draw = db.query(Draw).filter(Draw.id == draw_id).with_for_update().first()
            if draw and draw.status == DrawStatus.IN_PROGRESS.value:
                draw.status = DrawStatus.COMPLETED.value
                db.commit()
                logger.info(f'Draw completed, all emails sent: draw_id={draw_id}')

        return {
            "status": "success" if all_emails_sent else "partial",
            "message": (
                f"Draw {draw_id} fully completed"
                if all_emails_sent
                else f"Draw {draw_id} results ready, {email_summary.get('emails_failed', 0)} emails pending"
            ),
            "matches_created": len(results),
            **email_summary
        }

    except DrawNotFoundError as e:
        return _handle_error(db, draw_id, "not_found", str(e), logger.error)

    except DrawAlreadyCompletedError as e:
        return _handle_error(db, draw_id, "already_completed", str(e), logger.warning)

    except DrawAlreadyInProgressError as e:
        return _handle_error(db, draw_id, "already_in_progress", str(e), logger.warning)

    except InsufficientParticipantsError as e:
        _recover_draw_failure(db, draw_id)
        return _handle_error(db, draw_id, "insufficient_participants", str(e), logger.error)

    except DrawServiceException as e:
        _recover_draw_failure(db, draw_id)
        return _handle_error(db, draw_id, "service_error", str(e), logger.error)

    except Exception as e:
        logger.error(f'Unexpected error in draw task: draw_id={draw_id}, error={str(e)}', exc_info=True)
        _recover_draw_failure(db, draw_id)
        return _handle_error(db, draw_id, "unexpected", f"Unexpected error: {str(e)}", logger.error)

    finally:
        db.close()


def _send_draw_result_emails(
    db: Session,
    draw_id: int,
    draw_results: list
) -> Dict[str, Any]:
    """
    Send emails to participants who have not yet received one (idempotent).

    Only sends to participants where email_sent_at IS NULL.
    After each successful send, sets email_sent_at and commits immediately
    so that partial progress is preserved on crash.

    Args:
        db: Database session
        draw_id: ID of the draw
        draw_results: List of DrawResult objects

    Returns:
        Dictionary with email sending summary
    """
    try:
        draw = db.query(Draw).filter(Draw.id == draw_id).first()

        if not draw:
            logger.error(f'Draw not found after execution: draw_id={draw_id}')
            return {"email_error": "Draw not found after execution"}

        participants_dict = {p.id: p for p in draw.participants}
        email_service = EmailService()

        sent_count = 0
        skipped_count = 0
        failed_count = 0

        for draw_result in draw_results:
            giver = participants_dict.get(draw_result.giver_participant_id)
            receiver = participants_dict.get(draw_result.receiver_participant_id)

            if not giver or not receiver:
                logger.warning(
                    f"Missing participant for draw_result {draw_result.id}: "
                    f"giver={giver.id if giver else None}, receiver={receiver.id if receiver else None}"
                )
                continue

            if giver.email_sent_at is not None:
                skipped_count += 1
                continue

            success = email_service.send_draw_result_email(
                draw=draw,
                giver=giver,
                receiver=receiver
            )

            if success:
                giver.email_sent_at = datetime.now(timezone.utc)
                try:
                    db.commit()
                except Exception:
                    db.rollback()
                    logger.error(f'Failed to commit email_sent_at for participant {giver.id}')
                sent_count += 1
            else:
                failed_count += 1

        return {
            "emails_sent": sent_count,
            "emails_skipped": skipped_count,
            "emails_failed": failed_count,
            "emails_total": sent_count + skipped_count + failed_count
        }

    except Exception as email_error:
        logger.error(
            f'Failed to send emails for draw {draw_id}: {str(email_error)}',
            exc_info=True
        )
        return {"email_error": str(email_error)}


def _handle_error(
    db: Session,
    draw_id: int,
    error_type: str,
    message: str,
    log_func
) -> Dict[str, str]:
    """Handle error and return error response"""
    log_func(f'{error_type}: draw_id={draw_id}, error={message}')
    db.rollback()
    return {
        "status": "error",
        "error_type": error_type,
        "message": message
    }


def _recover_draw_failure(db: Session, draw_id: int) -> None:
    """
    Recover draw after a failure during execution phase.

    Decision logic:
    - If draw_results exist → keep IN_PROGRESS (emails may be partial, resumable)
    - If no draw_results → reset to ACTIVE (can retry execution from scratch)
    - COMPLETED status is never touched.
    """
    try:
        db.rollback()

        committed_results = db.query(DrawResult).filter(
            DrawResult.draw_id == draw_id
        ).first()

        if committed_results:
            logger.info(
                f'Draw had committed results, keeping IN_PROGRESS for email resume: draw_id={draw_id}'
            )
        else:
            draw = db.query(Draw).filter(Draw.id == draw_id).with_for_update().first()
            if draw and draw.status == DrawStatus.IN_PROGRESS.value:
                draw.status = DrawStatus.ACTIVE.value
                db.commit()
                logger.info(
                    f'No committed results, reset to ACTIVE for retry: draw_id={draw_id}'
                )
    except Exception as recover_error:
        logger.error(
            f'Failed to recover draw after failure: draw_id={draw_id}, '
            f'error={str(recover_error)}',
            exc_info=True
        )
        db.rollback()
