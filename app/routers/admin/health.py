"""
Admin health check, dashboard, and config-validation endpoints
"""

import asyncio
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import text
from sqlalchemy.orm import Session, joinedload

from app.config import ENVIRONMENT
from app.database import get_db
from app.dependencies.auth import get_current_admin_user
from app.models import (
    EmailCommunication as EmailCommunicationModel,
)
from app.models import (
    Volunteer as VolunteerModel,
)
from app.routers.admin.helpers import (
    bot_routes_mounted,
    get_email_summary,
    get_volunteer_summary,
    get_weekly_reminder_run_health,
)
from app.services import service_health, startup_checks
from app.services.email_service import email_service
from app.services.google_sheets import sheets_service
from app.services.volunteer_activity import select_lapsed_volunteers
from app.utils.config_helper import ConfigHelper
from app.utils.logging_config import get_api_logger
from app.utils.timeout import timeout_handler

logger = get_api_logger()

router = APIRouter()
templates = Jinja2Templates(directory="templates/web")


@router.get("/dashboard", response_class=HTMLResponse)
@timeout_handler(timeout_seconds=10.0)
async def admin_dashboard(
    request: Request,
    db: Session = Depends(get_db),
    current_admin: dict[str, Any] = Depends(get_current_admin_user),
):
    """Render the admin dashboard page"""
    try:
        volunteers = (
            db.query(VolunteerModel)
            .options(joinedload(VolunteerModel.email_communications))
            .all()
        )
        lapsed_ids = {v["id"] for v in select_lapsed_volunteers(db)["volunteers"]}
        volunteer_data = get_volunteer_summary(volunteers, lapsed_ids)

        communications = (
            db.query(EmailCommunicationModel)
            .options(joinedload(EmailCommunicationModel.volunteer))
            .order_by(EmailCommunicationModel.sent_at.desc())
            .limit(100)
            .all()
        )
        email_data = get_email_summary(communications)

        from app.services.settings_service import get_all_settings

        settings = [
            {"key": s.key, "value": s.value, "description": s.description}
            for s in get_all_settings(db)
        ]

        from app.config import APPLICATION_VERSION
        from app.services.email_bot.gates import ACCEPTANCE_GATES

        return templates.TemplateResponse(
            request,
            "admin/dashboard.html",
            {
                "total_volunteers": len(volunteer_data),
                "total_emails": len(email_data),
                "volunteers": volunteer_data,
                "emails": email_data,
                "settings": settings,
                "version": APPLICATION_VERSION,
                "acceptance_gates": dict(ACCEPTANCE_GATES),
                # The Bot Management tab talks only to app/routers/bot.py, so
                # it is rendered only while those routers are mounted.
                "bot_enabled": bot_routes_mounted(request.app),
            },
        )
    except Exception as e:
        logger.error(f"Failed to render admin dashboard: {str(e)}", exc_info=True)
        from fastapi.responses import RedirectResponse

        return RedirectResponse(url="/?error=Authentication failed", status_code=302)


@router.get("/service-health")
def get_service_health(db: Session = Depends(get_db)):
    """Each service's last known state and the backlog. Makes no remote call."""
    return service_health.get_snapshot(db)


@router.post("/service-health/check")
def check_service_health(force: bool = False, db: Session = Depends(get_db)):
    """Run the cheap, side-effect-free checks, then return the snapshot.

    Throttled: a run within the last minute is reused unless ``force`` is set.
    A plain ``def`` so the probes block a threadpool worker, not the loop.
    """
    ran = service_health.run_checks(db, force=force)
    db.expire_all()
    return {"ran": ran, **service_health.get_snapshot(db)}


@router.get("/config/validate")
def validate_configuration(db: Session = Depends(get_db)):
    """Validate that all required configuration settings are present"""
    try:
        missing_settings = []
        schedule_sheet_id = ConfigHelper.get_schedule_sheet_id(db)
        if not schedule_sheet_id:
            missing_settings.append("SCHEDULE_SIGNUP_LINK")

        new_signups_sheet_id = ConfigHelper.get_new_signups_sheet_id(db)
        if not new_signups_sheet_id:
            missing_settings.append("NEW_SIGNUPS_RESPONSES_LINK")

        if missing_settings:
            return {
                "status": "error",
                "message": f"Missing required settings: {', '.join(missing_settings)}",
                "missing_settings": missing_settings,
                "instructions": "Please configure these settings via the /settings/ endpoint",
            }
        return {
            "status": "success",
            "message": "All required configuration is set",
            "schedule_sheet_id": schedule_sheet_id,
            "new_signups_sheet_id": new_signups_sheet_id,
        }
    except Exception as e:
        logger.error(f"Configuration validation failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500, detail=f"Configuration validation failed: {str(e)}"
        ) from e


@router.get("/health")
async def comprehensive_health_check(db: Session = Depends(get_db)):
    """Comprehensive health check for all admin services"""
    try:
        health_status = {
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "environment": ENVIRONMENT,
            "services": {},
        }

        try:
            db.execute(text("SELECT 1"))
            health_status["services"]["database"] = "connected"
        except Exception as e:
            health_status["services"]["database"] = f"error: {str(e)}"
            health_status["status"] = "degraded"

        try:
            sheets_service.get_current_schedule_dates(db)
            health_status["services"]["google_sheets"] = "connected"
        except Exception as e:
            health_status["services"]["google_sheets"] = f"error: {str(e)}"
            health_status["status"] = "degraded"

        try:
            # Exercising the formatter, not reporting a real week: the count
            # is arbitrary and this subject is never sent.
            email_service.get_reminder_subject(
                datetime.now().date(), datetime.now().date(), 1
            )
            health_status["services"]["email_service"] = "available"
        except Exception as e:
            health_status["services"]["email_service"] = f"error: {str(e)}"
            health_status["status"] = "degraded"

        try:
            reminder_health = get_weekly_reminder_run_health(db)
            health_status["services"]["weekly_reminders"] = reminder_health
            if reminder_health["status"] != "ok":
                health_status["status"] = "degraded"
        except Exception as e:
            health_status["services"]["weekly_reminders"] = f"error: {str(e)}"
            health_status["status"] = "degraded"

        try:
            # The recorded outcomes of real sends and judge calls, which the
            # probes above cannot see: a key can pass a ping and still have
            # been failing every real call since yesterday.
            snapshot = service_health.get_snapshot(db)
            failing = [
                entry["key"]
                for entry in snapshot["services"]
                if entry["status"] == service_health.FAILING
            ]
            health_status["services"]["recorded_outcomes"] = {
                "counts": snapshot["counts"],
                "failing": failing,
            }
            if failing:
                health_status["status"] = "degraded"
        except Exception as e:
            health_status["services"]["recorded_outcomes"] = f"error: {str(e)}"
            health_status["status"] = "degraded"

        try:
            from app.config import SUPABASE_SECRET_KEY, SUPABASE_URL
            from app.services.auth_service import auth_service

            supabase_configured = bool(SUPABASE_URL and SUPABASE_SECRET_KEY)
            supabase_client_initialized = auth_service.admin_supabase is not None
            admin_service_available = False
            if supabase_configured and supabase_client_initialized:
                try:
                    await asyncio.wait_for(
                        auth_service._check_admin_db("test@example.com"), timeout=5.0
                    )
                    admin_service_available = True
                except (TimeoutError, Exception):
                    pass
            health_status["services"]["admin_service"] = {
                "available": admin_service_available,
                "supabase_configured": supabase_configured,
                "supabase_client_initialized": supabase_client_initialized,
            }
            if not admin_service_available:
                health_status["status"] = "degraded"
        except Exception as e:
            health_status["services"]["admin_service"] = f"error: {str(e)}"
            health_status["status"] = "degraded"

        # Whether each configured credential worked when this instance started
        # (app/services/startup_checks.py). A credential the remote refused
        # degrades health; one that could not be reached does not.
        startup = startup_checks.startup_check_summary()
        health_status["services"]["startup_checks"] = startup
        if startup["status"] == "problems":
            health_status["status"] = "degraded"

        try:
            from app.services.bot_service import BotService

            bot_service = BotService()
            bot_status = await bot_service.get_knowledge_status()
            health_status["services"]["bot_service"] = {
                "knowledge_base": bot_status["knowledge_service_available"],
                "embeddings": bot_status["embeddings_available"],
                "gemini": bot_status["gemini_available"],
                "google_docs": bot_status["document_service_available"],
                "supabase": bot_status["supabase_available"],
                "documents_count": bot_status["documents_count"],
            }
            if not any(
                [
                    bot_status["knowledge_service_available"],
                    bot_status["embeddings_available"],
                    bot_status["gemini_available"],
                ]
            ):
                health_status["status"] = "degraded"
        except Exception as e:
            health_status["services"]["bot_service"] = f"error: {str(e)}"
            health_status["status"] = "degraded"

        # startup_checks carries remote replies as text, so the word "error"
        # there can be an unreachable remote, which is not a degradation; its
        # own verdict was applied above.
        if health_status["status"] == "healthy" and any(
            "error" in str(s)
            for name, s in health_status["services"].items()
            if name != "startup_checks"
        ):
            health_status["status"] = "degraded"

        return health_status

    except Exception as e:
        logger.error(f"Comprehensive health check failed: {str(e)}", exc_info=True)
        return {
            "status": "unhealthy",
            "timestamp": datetime.now().isoformat(),
            "error": str(e),
        }
