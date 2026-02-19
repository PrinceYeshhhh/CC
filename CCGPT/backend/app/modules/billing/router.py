"""
Single billing router. Route → Service → DB; no DB queries in router.
"""

import io
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.api_v1.dependencies import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.billing import (
    BillingInfo,
    CheckoutRequest,
    CheckoutResponse,
    InvoicesResponse,
    PaymentMethodsResponse,
    UsageStats,
)
from app.services.stripe_service import stripe_service

from app.modules.billing.service import BillingService

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/info", response_model=BillingInfo)
async def get_billing_info(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = BillingService(db).get_billing_info(current_user)
    if result is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return result


@router.get("/status", response_model=BillingInfo)
async def get_billing_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = BillingService(db).get_billing_status(current_user)
    if result is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return result


@router.get("/usage", response_model=UsageStats)
async def get_usage_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = BillingService(db).get_usage_stats(current_user)
    if result is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return result


@router.get("/usage/history")
async def get_usage_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return BillingService(db).get_usage_history(current_user)


@router.post("/checkout")
async def create_checkout_legacy(
    plan: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if plan not in ["pro", "enterprise"]:
        raise HTTPException(status_code=400, detail="Invalid plan. Must be 'pro' or 'enterprise'")
    result = BillingService(db).checkout_legacy(current_user, plan)
    if result is None:
        raise HTTPException(status_code=404, detail="Workspace not found")
    return result


@router.post("/create-checkout-session", response_model=CheckoutResponse)
async def create_checkout_session(
    request: CheckoutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if request.plan_tier not in ["starter", "pro", "enterprise", "white_label"]:
        raise HTTPException(status_code=400, detail="Invalid plan tier")
    try:
        result = await BillingService(db).create_checkout_session(current_user, request)
        if result is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error creating checkout session: {e}")
        raise HTTPException(status_code=500, detail="Failed to create checkout session")


@router.get("/payment-methods", response_model=PaymentMethodsResponse)
async def get_payment_methods(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return BillingService(db).get_payment_methods_response(current_user)


@router.get("/invoices", response_model=InvoicesResponse)
async def get_invoices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return BillingService(db).get_invoices_response(current_user)


@router.get("/invoices/download-all")
async def download_all_invoices(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = BillingService(db).download_invoices_zip(current_user)
    if result is None:
        raise HTTPException(status_code=404, detail="No subscription or invoices found")
    zip_bytes, filename = result
    return StreamingResponse(
        io.BytesIO(zip_bytes),
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.post("/portal")
async def create_billing_portal_session(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result = await BillingService(db).create_portal_session(current_user)
        if result is None:
            raise HTTPException(status_code=404, detail="No active subscription found")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Error creating billing portal session: %s", e)
        raise HTTPException(status_code=500, detail="Failed to create billing portal session")


@router.get("/quota")
async def get_quota_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return BillingService(db).get_quota_info(current_user)


@router.post("/webhook")
async def handle_stripe_webhook(request: Request, db: Session = Depends(get_db)):
    body = await request.body()
    signature = request.headers.get("stripe-signature")
    if not signature:
        raise HTTPException(status_code=400, detail="Missing stripe-signature header")
    event = stripe_service.parse_webhook_event(body, signature)
    if not event:
        raise HTTPException(status_code=400, detail="Invalid webhook signature")
    logger.info("Processing Stripe webhook event: %s", event["type"])
    try:
        await BillingService(db).handle_webhook_event(event)
        return {"status": "success"}
    except Exception as e:
        logger.error("Error processing webhook %s: %s", event["type"], e)
        raise HTTPException(status_code=500, detail="Error processing webhook")
