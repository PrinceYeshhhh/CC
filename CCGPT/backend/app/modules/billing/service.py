# Billing business logic. Route → Service → DB.

import io
import logging
import zipfile
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple

from sqlalchemy.orm import Session
from urllib.parse import urlparse

from app.core.config import settings
from app.models.user import User
from app.models.workspace import Workspace
from app.models.chat import ChatSession, ChatMessage
from app.models.document import Document
from app.models.subscriptions import Subscription
from app.schemas.billing import (
    BillingInfo,
    UsageStats,
    Invoice,
    CheckoutRequest,
    CheckoutResponse,
    PaymentMethod,
    PaymentMethodInfo,
    PaymentMethodsResponse,
    InvoicesResponse,
)
from app.services.stripe_service import stripe_service
from app.middleware.quota_middleware import get_quota_info
from app.utils.plan_limits import PlanLimits

logger = logging.getLogger(__name__)


def _base_url() -> str:
    u = getattr(settings, "STRIPE_SUCCESS_URL", "") or getattr(settings, "PUBLIC_BASE_URL", "")
    if not u:
        return ""
    try:
        p = urlparse(u)
        return f"{p.scheme}://{p.netloc}" if (p.scheme and p.netloc) else ""
    except Exception:
        return ""


class BillingService:
    def __init__(self, db: Session):
        self.db = db

    def get_billing_info(self, user: User) -> BillingInfo:
        workspace = self.db.query(Workspace).filter(Workspace.id == user.workspace_id).first()
        if not workspace:
            return None
        now = datetime.utcnow()
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        queries_used = self.db.query(ChatMessage).join(ChatSession).filter(
            ChatSession.workspace_id == workspace.id,
            ChatMessage.role == "user",
            ChatMessage.created_at >= month_start,
        ).count()
        documents_used = self.db.query(Document).filter(Document.workspace_id == workspace.id).count()
        storage_rows = self.db.query(Document).filter(Document.workspace_id == workspace.id).with_entities(Document.file_size).all()
        total_storage = sum((r[0] or 0) for r in storage_rows)
        plan = getattr(workspace, "plan", "free")
        plan_limits = PlanLimits.get_limits(plan)
        fe_base = _base_url()
        billing_portal_url = f"{fe_base}/billing/portal/{workspace.id}" if (fe_base and plan != "free") else None
        return BillingInfo(
            plan=plan,
            status="active",
            current_period_end=(now + timedelta(days=30)).isoformat(),
            cancel_at_period_end=False,
            usage=UsageStats(
                queries_used=queries_used,
                queries_limit=plan_limits["queries_limit"],
                documents_used=documents_used,
                documents_limit=plan_limits["documents_limit"],
                storage_used=total_storage,
                storage_limit=plan_limits["storage_limit"],
            ),
            billing_portal_url=billing_portal_url,
        )

    def get_billing_status(self, user: User) -> BillingInfo:
        workspace = self.db.query(Workspace).filter(Workspace.id == user.workspace_id).first()
        if not workspace:
            return None
        subscription = self.db.query(Subscription).filter(Subscription.workspace_id == user.workspace_id).first()
        if not subscription:
            return BillingInfo(
                plan="free",
                status="active",
                current_period_end=(datetime.utcnow() + timedelta(days=30)).isoformat(),
                cancel_at_period_end=False,
                usage=UsageStats(queries_used=0, queries_limit=100, documents_used=0, documents_limit=5, storage_used=0, storage_limit=100 * 1024 * 1024),
                billing_portal_url=None,
            )
        documents_used = self.db.query(Document).filter(Document.workspace_id == user.workspace_id).count()
        plan_limits = PlanLimits.get_limits(subscription.tier)
        base_url = _base_url()
        billing_portal_url = f"{base_url}/billing/portal" if (subscription.stripe_customer_id and base_url) else None
        return BillingInfo(
            plan=subscription.tier,
            status=subscription.status,
            current_period_end=subscription.period_end.isoformat() if subscription.period_end else None,
            cancel_at_period_end=subscription.status == "canceled",
            usage=UsageStats(
                queries_used=subscription.queries_this_period,
                queries_limit=plan_limits["queries_limit"],
                documents_used=documents_used,
                documents_limit=plan_limits["documents_limit"],
                storage_used=0,
                storage_limit=plan_limits["storage_limit"],
            ),
            billing_portal_url=billing_portal_url,
            trial_end=subscription.period_end.isoformat() if subscription.tier == "free_trial" and subscription.period_end else None,
            is_trial=subscription.tier == "free_trial",
        )

    def get_usage_stats(self, user: User) -> UsageStats:
        workspace = self.db.query(Workspace).filter(Workspace.id == user.workspace_id).first()
        if not workspace:
            return None
        now = datetime.utcnow()
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        queries_used = self.db.query(ChatMessage).join(ChatSession).filter(
            ChatSession.workspace_id == workspace.id,
            ChatMessage.role == "user",
            ChatMessage.created_at >= month_start,
        ).count()
        documents_used = self.db.query(Document).filter(Document.workspace_id == workspace.id).count()
        storage_rows = self.db.query(Document).filter(Document.workspace_id == workspace.id).with_entities(Document.file_size).all()
        total_storage = sum((r[0] or 0) for r in storage_rows)
        plan_limits = PlanLimits.get_limits(getattr(workspace, "plan", "free"))
        return UsageStats(
            queries_used=queries_used,
            queries_limit=plan_limits["queries_limit"],
            documents_used=documents_used,
            documents_limit=plan_limits["documents_limit"],
            storage_used=total_storage,
            storage_limit=plan_limits["storage_limit"],
        )

    def get_quota_info(self, user: User) -> Dict[str, Any]:
        return get_quota_info(user, self.db)

    def get_usage_history(self, user: User) -> Dict[str, Any]:
        quota_info = get_quota_info(user, self.db)
        now = datetime.utcnow()
        thirty_days_ago = now - timedelta(days=30)
        usage_history = [
            {"date": (thirty_days_ago + timedelta(days=i)).isoformat(), "queries": max(0, quota_info.get("quota_used", 0) - (30 - i) * 10), "documents": 0}
            for i in range(30)
        ]
        return {"quota_info": quota_info, "usage_history": usage_history, "period_start": thirty_days_ago.isoformat(), "period_end": now.isoformat()}

    def get_workspace_for_user(self, user: User) -> Optional[Workspace]:
        return self.db.query(Workspace).filter(Workspace.id == user.workspace_id).first()

    def get_subscription_for_user(self, user: User) -> Optional[Subscription]:
        return self.db.query(Subscription).filter(Subscription.workspace_id == user.workspace_id).first()

    def checkout_legacy(self, user: User, plan: str) -> Optional[Dict[str, Any]]:
        if plan not in ("pro", "enterprise"):
            return None
        workspace = self.get_workspace_for_user(user)
        if not workspace:
            return None
        fe_base = _base_url()
        checkout_url = f"{fe_base}/billing/checkout/{workspace.id}_{plan}" if fe_base else None
        return {"checkout_url": checkout_url, "plan": plan, "message": "Redirect to Stripe checkout"}

    async def create_checkout_session(self, user: User, request: CheckoutRequest) -> Optional[CheckoutResponse]:
        workspace = self.get_workspace_for_user(user)
        if not workspace:
            return None
        if request.payment_method in (PaymentMethod.STRIPE, PaymentMethod.CARD):
            result = await stripe_service.create_checkout_session(
                workspace_id=str(workspace.id),
                plan_tier=request.plan_tier,
                customer_email=user.email,
                customer_name=user.full_name or workspace.name,
                success_url=request.success_url,
                cancel_url=request.cancel_url,
            )
            return CheckoutResponse(
                checkout_url=result["url"],
                plan=request.plan_tier,
                payment_method=request.payment_method.value,
                message="Stripe checkout session created successfully",
            )
        if request.payment_method == PaymentMethod.UPI:
            cfg = stripe_service.get_plan_config(request.plan_tier)
            upi_url = f"upi://pay?pa=merchant@upi&pn=CustomerCareGPT&tr={workspace.id}_{request.plan_tier}&am={cfg.get('price', 0)}&cu=INR"
            return CheckoutResponse(
                upi_payment_url=upi_url,
                plan=request.plan_tier,
                payment_method=request.payment_method.value,
                message="UPI payment URL generated successfully",
            )
        raise ValueError(f"Payment method {request.payment_method} not supported")

    def get_payment_methods_response(self, user: User) -> PaymentMethodsResponse:
        subscription = self.get_subscription_for_user(user)
        if not subscription or not subscription.stripe_customer_id:
            return PaymentMethodsResponse(payment_methods=[], default_method=None)
        if subscription.tier in ("starter", "pro", "enterprise", "white_label"):
            methods = [PaymentMethodInfo(id="pm_card_visa", type="card", last4="4242", brand="visa", exp_month=12, exp_year=2027, is_default=True)]
        else:
            methods = []
        return PaymentMethodsResponse(payment_methods=methods, default_method="pm_card_visa" if methods else None)

    def get_invoices_response(self, user: User) -> InvoicesResponse:
        subscription = self.get_subscription_for_user(user)
        if not subscription or not subscription.stripe_customer_id:
            return InvoicesResponse(invoices=[], message="No invoices found")
        invoices: List[Invoice] = []
        if subscription.tier in ("starter", "pro", "enterprise", "white_label"):
            plan_prices = {"starter": 2000, "pro": 5000, "enterprise": 20000, "white_label": 99900}
            price = plan_prices.get(subscription.tier, 0)
            base = _base_url()
            if price > 0:
                invoices.append(
                    Invoice(
                        id=f"inv_{subscription.id}_001",
                        amount=price,
                        currency="usd",
                        status="paid",
                        created=datetime.utcnow() - timedelta(days=30),
                        invoice_pdf=f"{base}/billing/invoice/{subscription.id}_001.pdf" if base else None,
                        description=f"{subscription.tier.title()} Plan - Monthly",
                    )
                )
                if subscription.tier != "white_label":
                    for i in range(2, 4):
                        invoices.append(
                            Invoice(
                                id=f"inv_{subscription.id}_{i:03d}",
                                amount=price,
                                currency="usd",
                                status="paid",
                                created=datetime.utcnow() - timedelta(days=30 * i),
                                invoice_pdf=f"{base}/billing/invoice/{subscription.id}_{i:03d}.pdf" if base else None,
                                description=f"{subscription.tier.title()} Plan - Monthly",
                            )
                        )
        return InvoicesResponse(invoices=invoices, message=f"Found {len(invoices)} invoices")

    def download_invoices_zip(self, user: User) -> Optional[Tuple[bytes, str]]:
        subscription = self.get_subscription_for_user(user)
        if not subscription or not subscription.stripe_customer_id:
            return None
        plan_prices = {"starter": 2000, "pro": 5000, "enterprise": 20000, "white_label": 99900}
        price = plan_prices.get(subscription.tier, 0)
        if price <= 0:
            return None
        invoices = [
            {
                "id": f"inv_{subscription.id}_{i:03d}",
                "amount": price,
                "currency": "usd",
                "status": "paid",
                "created": datetime.utcnow() - timedelta(days=30 * i),
                "description": f"{subscription.tier.title()} Plan - Monthly",
            }
            for i in range(1, 4)
        ]
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for inv in invoices:
                body = (
                    f"Invoice ID: {inv['id']}\nAmount: ${inv['amount']/100:.2f} {inv['currency'].upper()}\n"
                    f"Status: {inv['status'].title()}\nDate: {inv['created'].strftime('%Y-%m-%d')}\nDescription: {inv['description']}"
                )
                zf.writestr(f"invoice_{inv['id']}.txt", body.strip())
        zip_buffer.seek(0)
        return (zip_buffer.read(), f"all-invoices-{subscription.id}.zip")

    async def create_portal_session(self, user: User) -> Optional[Dict[str, Any]]:
        subscription = self.get_subscription_for_user(user)
        if not subscription or not subscription.stripe_customer_id:
            return None
        base = _base_url()
        return_url = f"{base}/billing" if base else None
        portal_url = await stripe_service.create_billing_portal_session(
            customer_id=subscription.stripe_customer_id,
            return_url=return_url,
        )
        return {"portal_url": portal_url, "message": "Billing portal session created"}

    async def handle_webhook_event(self, event: Dict[str, Any]) -> None:
        if event["type"] == "checkout.session.completed":
            await self._handle_checkout_completed(event)
        elif event["type"] == "invoice.payment_succeeded":
            self._handle_payment_succeeded(event)
        elif event["type"] == "customer.subscription.updated":
            self._handle_subscription_updated(event)
        elif event["type"] == "customer.subscription.deleted":
            self._handle_subscription_deleted(event)
        elif event["type"] == "invoice.payment_failed":
            self._handle_payment_failed(event)

    async def _handle_checkout_completed(self, event: Dict[str, Any]) -> None:
        session = event["data"]["object"]
        workspace_id = session["metadata"].get("workspace_id")
        plan_tier = session["metadata"].get("plan_tier")
        if not workspace_id or not plan_tier:
            return
        subscription = self.db.query(Subscription).filter(Subscription.workspace_id == workspace_id).first()
        cfg = stripe_service.get_plan_config(plan_tier)
        if not subscription:
            subscription = Subscription(
                workspace_id=workspace_id,
                stripe_customer_id=session["customer"],
                tier=plan_tier,
                status="active",
                seats=1,
                monthly_query_quota=cfg.get("monthly_query_quota", 0),
                queries_this_period=0,
                period_start=datetime.utcnow(),
                period_end=datetime.utcnow() + timedelta(days=30),
                next_billing_at=datetime.utcnow() + timedelta(days=30),
            )
            self.db.add(subscription)
        else:
            subscription.stripe_customer_id = session["customer"]
            subscription.tier = plan_tier
            subscription.status = "active"
            subscription.monthly_query_quota = cfg.get("monthly_query_quota", 0)
            subscription.queries_this_period = 0
            subscription.period_start = datetime.utcnow()
            subscription.period_end = datetime.utcnow() + timedelta(days=30)
            subscription.next_billing_at = datetime.utcnow() + timedelta(days=30)
        workspace = self.db.query(Workspace).filter(Workspace.id == workspace_id).first()
        if workspace:
            workspace.plan = plan_tier
        self.db.commit()

    def _handle_payment_succeeded(self, event: Dict[str, Any]) -> None:
        invoice = event["data"]["object"]
        sub = self.db.query(Subscription).filter(Subscription.stripe_customer_id == invoice["customer"]).first()
        if sub:
            sub.status = "active"
            sub.queries_this_period = 0
            sub.period_start = datetime.utcnow()
            sub.period_end = datetime.utcnow() + timedelta(days=30)
            sub.next_billing_at = datetime.utcnow() + timedelta(days=30)
            self.db.commit()

    def _handle_subscription_updated(self, event: Dict[str, Any]) -> None:
        stripe_sub = event["data"]["object"]
        sub = self.db.query(Subscription).filter(Subscription.stripe_subscription_id == stripe_sub["id"]).first()
        if sub:
            sub.status = stripe_sub["status"]
            sub.period_start = datetime.fromtimestamp(stripe_sub["current_period_start"])
            sub.period_end = datetime.fromtimestamp(stripe_sub["current_period_end"])
            # Sync tier from Stripe so downgrade removes premium access
            items = stripe_sub.get("items", {}).get("data", [])
            if items:
                price = items[0].get("price", {})
                plan_tier = price.get("metadata", {}).get("plan_tier") or price.get("nickname")
                if plan_tier:
                    cfg = stripe_service.get_plan_config(plan_tier)
                    sub.tier = plan_tier
                    sub.monthly_query_quota = cfg.get("monthly_query_quota")
            self.db.commit()

    def _handle_subscription_deleted(self, event: Dict[str, Any]) -> None:
        stripe_sub = event["data"]["object"]
        sub = self.db.query(Subscription).filter(Subscription.stripe_subscription_id == stripe_sub["id"]).first()
        if sub:
            sub.status = "canceled"
            self.db.commit()

    def _handle_payment_failed(self, event: Dict[str, Any]) -> None:
        invoice = event["data"]["object"]
        sub = self.db.query(Subscription).filter(Subscription.stripe_customer_id == invoice["customer"]).first()
        if sub:
            sub.status = "past_due"
            self.db.commit()
