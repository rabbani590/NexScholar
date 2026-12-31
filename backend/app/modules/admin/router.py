"""Administrator API. Every route needs the admin role and a session that passed two-step sign-in.
Administrators see accounts, money and totals. They get no route to research content."""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Response
from pydantic import AwareDatetime
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.deps import AdminUser, PageDep, SessionDep, SuperAdminUser, require_admin
from app.errors import AppError, NotFound
from app.models import AuditLog, User
from app.modules.admin import integrations, service
from app.modules.admin.schemas import (
    AccountRole,
    AuditList,
    AuditRow,
    CancelIn,
    ContractIn,
    ContractPatch,
    ContractPaymentIn,
    GrantIn,
    InstitutionAdminIn,
    InstitutionAdminList,
    InstitutionAdminRow,
    InstitutionStatusIn,
    IntegrationList,
    IntegrationOut,
    IntegrationTest,
    LimitsOut,
    LimitsPatch,
    MetricsOut,
    ModelsConfig,
    OverrideIn,
    PaymentAdminList,
    PaymentRow,
    PlanAdminList,
    PlanAdminOut,
    PlanIn,
    PlanPatch,
    PublishIn,
    RefundIn,
    RefundList,
    RefundOut,
    SecretIn,
    SkillAdminList,
    SkillId,
    SkillPatch,
    SkillRow,
    SubscriptionList,
    SubscriptionRow,
    UserDetail,
    UserList,
    UserPatch,
    UserRow,
)
from app.modules.admin.usage_source import month_start, usage_total
from app.modules.billing import service as billing
from app.modules.billing.models import BudgetOverride, Payment, Plan, Refund, Subscription
from app.modules.institutions import service as institutions
from app.modules.institutions.models import Institution
from app.modules.institutions.schemas import InstitutionIn, InstitutionOut, InvitedOut, MemberOut
from app.modules.institutions.schemas import ReportOut as InstitutionReport
from app.modules.registry import load
from app.ratelimit import hit
from app.security import audit

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(require_admin)])


async def _total(session: AsyncSession, query) -> int:
    return int(await session.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0)


@router.get("/metrics", response_model=MetricsOut)
async def metrics(session: SessionDep):
    return await service.metrics(session)


# ---------------------------------------------------------------- users


@router.get("/users", response_model=UserList)
async def users(
    session: SessionDep,
    page: PageDep,
    q: str | None = None,
    role: AccountRole | None = None,
    is_active: bool | None = None,
):
    query = select(User)
    if q:
        query = query.where(or_(User.email.icontains(q, autoescape=True), User.name.icontains(q, autoescape=True)))
    if role:
        query = query.where(User.role == role)
    if is_active is not None:
        query = query.where(User.is_active.is_(is_active))
    rows = await session.scalars(query.order_by(User.created_at.desc(), User.id).limit(page.limit).offset(page.offset))
    return {"items": list(rows), "total": await _total(session, query)}


@router.get("/users/{user_id}", response_model=UserDetail)
async def user_detail(user_id: uuid.UUID, session: SessionDep):
    user = await session.get(User, user_id)
    if user is None:
        raise NotFound("User")
    now = datetime.now(UTC)
    return UserDetail(
        **UserRow.model_validate(user).model_dump(),
        premium=await billing.has_premium(session, user_id),
        ai_budget_usd=float(await billing.budget_for(session, user_id)),
        ai_usage_this_month=await usage_total(session, month_start(now), now, user_ids=[user_id]),
        subscriptions=await _subscription_rows(session, _subscriptions().where(Subscription.user_id == user_id)),
    )


@router.patch("/users/{user_id}", response_model=UserRow)
async def update_user(user_id: uuid.UUID, data: UserPatch, admin: AdminUser, session: SessionDep):
    """Any change signs the person out everywhere."""
    return await service.update_user(session, admin, user_id, data.model_dump())


# ---------------------------------------------------------------- subscriptions


def _subscriptions():
    return (
        select(Subscription, User.email, Institution.name, Plan.code)
        .outerjoin(User, User.id == Subscription.user_id)
        .outerjoin(Institution, Institution.id == Subscription.institution_id)
        .join(Plan, Plan.id == Subscription.plan_id)
    )


async def _subscription_rows(session: AsyncSession, query) -> list[SubscriptionRow]:
    rows = (await session.execute(query.order_by(Subscription.created_at.desc(), Subscription.id))).all()
    return [
        SubscriptionRow.model_validate(s).model_copy(
            update={"user_email": email, "institution_name": name, "plan_code": code}
        )
        for s, email, name, code in rows
    ]


async def _one(session: AsyncSession, subscription_id: uuid.UUID) -> SubscriptionRow:
    return (await _subscription_rows(session, _subscriptions().where(Subscription.id == subscription_id)))[0]


@router.get("/subscriptions", response_model=SubscriptionList)
async def subscriptions(
    session: SessionDep,
    page: PageDep,
    status: str | None = None,
    provider: str | None = None,
    q: str | None = None,
    institution_id: uuid.UUID | None = None,
):
    query = _subscriptions()
    if status:
        query = query.where(Subscription.status == status)
    if provider:
        query = query.where(Subscription.provider == provider)
    if institution_id:
        query = query.where(Subscription.institution_id == institution_id)
    if q:
        query = query.where(
            or_(User.email.icontains(q, autoescape=True), Institution.name.icontains(q, autoescape=True))
        )
    total = await _total(session, query.with_only_columns(Subscription.id))
    return {
        "items": await _subscription_rows(session, query.limit(page.limit).offset(page.offset)),
        "total": total,
    }


@router.post("/subscriptions/grant", response_model=SubscriptionRow, status_code=201)
async def grant(data: GrantIn, admin: AdminUser, session: SessionDep):
    """Complimentary access for one person, at no charge and with an end date. Recorded in the audit log."""
    if await session.get(User, data.user_id) is None:
        raise NotFound("User")
    plan = await _plan_by_code(session, data.plan_code, "individual")
    row = await service.create_contract(
        session,
        admin.id,
        user_id=data.user_id,
        institution_id=None,
        plan=plan,
        seats=1,
        amount_minor=0,
        currency=plan.currency,
        starts_at=datetime.now(UTC),
        ends_at=data.ends_at,
        reference=f"complimentary: {data.reason}"[:120],
    )
    return await _one(session, row.id)


@router.post("/subscriptions/{subscription_id}/cancel", response_model=SubscriptionRow)
async def cancel(subscription_id: uuid.UUID, data: CancelIn, admin: AdminUser, session: SessionDep):
    await billing.cancel(session, subscription_id, admin.id, at_period_end=data.at_period_end)
    return await _one(session, subscription_id)


@router.post("/subscriptions/{subscription_id}/sync", response_model=SubscriptionRow)
async def sync(subscription_id: uuid.UUID, session: SessionDep):
    """Read the current state back from the payment provider, for example after a missed webhook."""
    await billing.refresh(session, subscription_id)
    return await _one(session, subscription_id)


# ---------------------------------------------------------------- plans


async def _plan_by_code(session: AsyncSession, code: str, kind: str) -> Plan:
    await billing.list_plans(session)
    plan = await session.scalar(select(Plan).where(Plan.code == code, Plan.kind == kind))
    if plan is None:
        raise NotFound("Plan")
    return plan


async def _plan(session: AsyncSession, plan_id: uuid.UUID) -> Plan:
    plan = await session.scalar(select(Plan).where(Plan.id == plan_id).with_for_update())
    if plan is None:
        raise NotFound("Plan")
    return plan


@router.get("/plans", response_model=PlanAdminList)
async def plans(session: SessionDep):
    items = await billing.list_plans(session, include_inactive=True)
    return {"items": items, "total": len(items)}


@router.post("/plans", response_model=PlanAdminOut, status_code=201)
async def create_plan(data: PlanIn, admin: AdminUser, session: SessionDep):
    await billing.list_plans(session)
    if await session.scalar(select(Plan.id).where(Plan.code == data.code)):
        raise AppError(409, "plan_exists", "A plan with this code already exists")
    plan = Plan(**data.model_dump(), active=True, provider_refs={})
    session.add(plan)
    await audit(session, admin.id, "admin.plan_created", data.code, data.model_dump(mode="json"))
    await session.commit()
    return plan


@router.patch("/plans/{plan_id}", response_model=PlanAdminOut)
async def update_plan(plan_id: uuid.UUID, data: PlanPatch, admin: AdminUser, session: SessionDep):
    """A new price applies to new subscribers only, and must be published to the providers again."""
    plan = await _plan(session, plan_id)
    changes = data.model_dump(exclude_none=True)
    if any(k in changes and changes[k] != getattr(plan, k) for k in ("amount_minor", "currency")):
        plan.provider_refs = {}
    for key, value in changes.items():
        setattr(plan, key, value)
    await audit(session, admin.id, "admin.plan_updated", plan.code, data.model_dump(mode="json", exclude_none=True))
    await session.commit()
    await session.refresh(plan)
    return plan


@router.post("/plans/{plan_id}/publish", response_model=PlanAdminOut)
async def publish_plan(plan_id: uuid.UUID, data: PublishIn, admin: AdminUser, session: SessionDep):
    """Create this plan's price at the payment provider, so that checkout can use it."""
    plan = await _plan(session, plan_id)
    if plan.amount_minor is None:
        raise AppError(409, "no_price", "A plan sold by contract has no price to publish")
    if data.provider in plan.provider_refs:
        raise AppError(409, "already_published", "This price is already set up with the provider")
    provider = billing.PROVIDERS[data.provider]
    try:
        ref = await provider.create_plan(
            name=f"NexScholar {plan.name}",
            amount_minor=plan.amount_minor,
            currency=plan.currency,
            interval=plan.interval,
        )
    except (billing.ProviderError, billing.NotConfigured) as exc:
        raise billing.provider_failure(exc) from exc
    plan.provider_refs = {**plan.provider_refs, data.provider: ref}
    await audit(session, admin.id, "admin.plan_published", plan.code, {"provider": data.provider, "ref": ref})
    await session.commit()
    await session.refresh(plan)
    return plan


# ---------------------------------------------------------------- AI limits, models, skills


@router.get("/limits", response_model=LimitsOut)
async def limits(session: SessionDep):
    rows = await session.execute(
        select(BudgetOverride, User.email).join(User, User.id == BudgetOverride.user_id).order_by(User.email)
    )
    return {
        "default_budget_usd": float(await service.default_budget(session)),
        "alert_threshold_pct": await service.get_setting(session, "ai.alert_threshold_pct"),
        "plans": [
            {"id": p.id, "code": p.code, "ai_budget_usd": float(p.ai_budget_usd)}
            for p in await billing.list_plans(session, include_inactive=True)
        ],
        "overrides": [
            {
                "user_id": o.user_id,
                "email": email,
                "ai_budget_usd": float(o.ai_budget_usd),
                "reason": o.reason,
            }
            for o, email in rows
        ],
    }


@router.patch("/limits", response_model=LimitsOut)
async def update_limits(data: LimitsPatch, admin: AdminUser, session: SessionDep):
    """The default applies to people without a plan. Plan budgets are changed on the plan."""
    admin_id = admin.id
    if data.default_budget_usd is not None:
        await service.set_setting(session, admin_id, "ai.default_budget_usd", str(data.default_budget_usd))
    if data.alert_threshold_pct is not None:
        await service.set_setting(session, admin_id, "ai.alert_threshold_pct", data.alert_threshold_pct)
    return await limits(session)


@router.put("/limits/users/{user_id}", response_model=LimitsOut)
async def set_override(user_id: uuid.UUID, data: OverrideIn, admin: AdminUser, session: SessionDep):
    await service.set_override(session, admin.id, user_id, data.ai_budget_usd, data.reason)
    return await limits(session)


@router.delete("/limits/users/{user_id}", status_code=204)
async def clear_override(user_id: uuid.UUID, admin: AdminUser, session: SessionDep):
    row = await session.get(BudgetOverride, user_id)
    if row is None:
        raise NotFound("Override")
    await session.delete(row)
    await audit(session, admin.id, "admin.budget_override_cleared", str(user_id))
    await session.commit()
    return Response(status_code=204)


@router.get("/models", response_model=ModelsConfig)
async def models(session: SessionDep):
    return await service.model_config(session)


@router.put("/models", response_model=ModelsConfig)
async def set_models(data: ModelsConfig, admin: AdminUser, session: SessionDep):
    """Empty values mean the AI gateway's own defaults."""
    await service.set_setting(session, admin.id, "ai.models", data.model_dump())
    return data


async def _skill_rows(session: AsyncSession) -> list[SkillRow]:
    disabled = await service.disabled_skills(session)
    catalogue = load("skills", "catalog")
    names = {s.id: s.name for s in catalogue.skills()} if catalogue is not None else {}
    return [SkillRow(id=i, name=names.get(i), enabled=i not in disabled) for i in sorted(names.keys() | disabled)]


@router.get("/skills", response_model=SkillAdminList)
async def skills(session: SessionDep):
    items = await _skill_rows(session)
    return {"items": items, "total": len(items)}


@router.patch("/skills/{skill_id}", response_model=SkillRow)
async def set_skill(skill_id: SkillId, data: SkillPatch, admin: AdminUser, session: SessionDep):
    admin_id = admin.id
    known = {s.id: s for s in await _skill_rows(session)}
    if skill_id not in known:
        raise NotFound("Skill")
    await billing._lock(session, "admin-skills")
    disabled = await service.disabled_skills(session)
    changed = disabled - {skill_id} if data.enabled else disabled | {skill_id}
    await service.set_setting(session, admin_id, "skills.disabled", sorted(changed))
    return SkillRow(id=skill_id, name=known[skill_id].name, enabled=data.enabled)


# ---------------------------------------------------------------- provider keys (super admin only)


@router.get("/integrations", response_model=IntegrationList)
async def list_integrations(_: SuperAdminUser, session: SessionDep):
    items = [await integrations.status(session, p) for p in integrations.INTEGRATIONS]
    return {"items": items, "total": len(items)}


@router.get("/integrations/{provider}", response_model=IntegrationOut)
async def get_integration(provider: str, _: SuperAdminUser, session: SessionDep):
    return await integrations.status(session, provider)


@router.put("/integrations/{provider}", response_model=IntegrationOut)
async def save_integration(provider: str, data: SecretIn, admin: SuperAdminUser, session: SessionDep):
    """Saves the key, which then wins over the environment variable. It can never be read back."""
    return await integrations.save(session, admin.id, provider, data.secret.get_secret_value())


@router.delete("/integrations/{provider}", response_model=IntegrationOut)
async def remove_integration(provider: str, admin: SuperAdminUser, session: SessionDep):
    """Forgets the saved key. The one from the environment, if any, is used again."""
    return await integrations.remove(session, admin.id, provider)


@router.post("/integrations/{provider}/test", response_model=IntegrationTest)
async def test_integration(provider: str, admin: SuperAdminUser, session: SessionDep):
    """Asks the provider whether it accepts the key in use. Costs nothing."""
    await hit("integration-test", str(admin.id), 10, 60)
    return await integrations.test(session, admin.id, provider)


# ---------------------------------------------------------------- institutions


async def _institution_row(session: AsyncSession, institution: Institution) -> InstitutionAdminRow:
    return InstitutionAdminRow(
        **InstitutionOut.model_validate(institution).model_dump(),
        seats=await billing.seat_capacity(session, institution.id),
        seats_used=await institutions.seats_used(session, institution.id),
    )


@router.get("/institutions", response_model=InstitutionAdminList)
async def list_institutions(session: SessionDep, page: PageDep, q: str | None = None):
    query = select(Institution)
    if q:
        query = query.where(Institution.name.icontains(q, autoescape=True))
    rows = list(await session.scalars(query.order_by(Institution.name).limit(page.limit).offset(page.offset)))
    return {
        "items": [await _institution_row(session, i) for i in rows],
        "total": await _total(session, query),
    }


@router.post("/institutions", response_model=InstitutionAdminRow, status_code=201)
async def create_institution(data: InstitutionIn, admin: AdminUser, session: SessionDep, tasks: BackgroundTasks):
    """Creates the institution and invites its first administrator, who accepts after signing in."""
    if await session.scalar(select(Institution.id).where(Institution.name == data.name)):
        raise AppError(409, "institution_exists", "An institution with this name already exists")
    institution = Institution(id=uuid.uuid4(), name=data.name, country=data.country, billing_email=data.billing_email)
    session.add(institution)
    await session.flush()
    await audit(session, admin.id, "admin.institution_created", str(institution.id), {"name": data.name})
    member = await institutions.invite(
        session,
        admin.id,
        institution.id,
        email=data.admin_email,
        role="admin",
        department_id=None,
        seat=False,
    )
    await institutions.mail_invitation(session, tasks, member)
    return await _institution_row(session, institution)


@router.patch("/institutions/{institution_id}", response_model=InstitutionAdminRow)
async def set_institution_status(
    institution_id: uuid.UUID, data: InstitutionStatusIn, admin: AdminUser, session: SessionDep
):
    """A deactivated institution gives no access. Its contracts are not cancelled."""
    institution = await institutions.lock(session, institution_id)
    institution.active = data.active
    await audit(session, admin.id, "admin.institution_status", str(institution_id), {"active": data.active})
    await session.commit()
    await session.refresh(institution)
    return await _institution_row(session, institution)


@router.post("/institutions/{institution_id}/admins", response_model=InvitedOut, status_code=201)
async def invite_institution_admin(
    institution_id: uuid.UUID,
    data: InstitutionAdminIn,
    admin: AdminUser,
    session: SessionDep,
    tasks: BackgroundTasks,
):
    """Invite another administrator, for example after the only one closed their account."""
    member = await institutions.invite(
        session, admin.id, institution_id, email=data.email, role="admin", department_id=None, seat=False
    )
    queued = await institutions.mail_invitation(session, tasks, member)
    return InvitedOut(**MemberOut.model_validate(member).model_dump(), email_queued=queued)


@router.get("/institutions/{institution_id}/report", response_model=InstitutionReport)
async def institution_report(institution_id: uuid.UUID, session: SessionDep):
    if await session.get(Institution, institution_id) is None:
        raise NotFound("Institution")
    return await institutions.report(session, institution_id)


@router.post("/institutions/{institution_id}/contracts", response_model=SubscriptionRow, status_code=201)
async def create_contract(institution_id: uuid.UUID, data: ContractIn, admin: AdminUser, session: SessionDep):
    await institutions.lock(session, institution_id)
    plan = await _plan_by_code(session, data.plan_code, "institution")
    row = await service.create_contract(
        session,
        admin.id,
        user_id=None,
        institution_id=institution_id,
        plan=plan,
        seats=data.seats,
        amount_minor=data.amount_minor,
        currency=data.currency,
        starts_at=data.starts_at,
        ends_at=data.ends_at,
        reference=data.reference,
    )
    return await _one(session, row.id)


async def _contract(session: AsyncSession, institution_id: uuid.UUID, contract_id: uuid.UUID) -> Subscription:
    row = await session.scalar(
        select(Subscription)
        .where(
            Subscription.id == contract_id,
            Subscription.institution_id == institution_id,
            Subscription.provider == "contract",
        )
        .with_for_update()
    )
    if row is None:
        raise NotFound("Contract")
    return row


@router.patch("/institutions/{institution_id}/contracts/{contract_id}", response_model=SubscriptionRow)
async def change_seats(
    institution_id: uuid.UUID,
    contract_id: uuid.UUID,
    data: ContractPatch,
    admin: AdminUser,
    session: SessionDep,
):
    await institutions.lock(session, institution_id)
    row = await _contract(session, institution_id, contract_id)
    before, row.seats = row.seats, data.seats
    await session.flush()
    used = await institutions.seats_used(session, institution_id)
    if data.seats < before and used > await billing.seat_capacity(session, institution_id):
        raise AppError(409, "seats_in_use", "More seats than this are in use. Free some first.", {"used": used})
    await audit(session, admin.id, "admin.contract_seats", str(contract_id), {"from": before, "to": data.seats})
    await session.commit()
    return await _one(session, contract_id)


@router.post(
    "/institutions/{institution_id}/contracts/{contract_id}/payments",
    response_model=PaymentRow,
    status_code=201,
)
async def record_contract_payment(
    institution_id: uuid.UUID,
    contract_id: uuid.UUID,
    data: ContractPaymentIn,
    admin: AdminUser,
    session: SessionDep,
):
    """Record an invoice paid by bank transfer. NexScholar did not collect this money itself."""
    contract = await _contract(session, institution_id, contract_id)
    if await session.scalar(
        select(Payment.id).where(Payment.provider == "contract", Payment.provider_payment_id == data.reference)
    ):
        raise AppError(409, "payment_exists", "A payment with this reference is already recorded")
    payment = Payment(
        subscription_id=contract.id,
        institution_id=institution_id,
        provider="contract",
        provider_payment_id=data.reference,
        amount_minor=data.amount_minor,
        currency=data.currency,
        status="paid",
        paid_at=data.paid_at,
    )
    session.add(payment)
    await audit(session, admin.id, "admin.contract_payment", str(contract_id), data.model_dump(mode="json"))
    await session.commit()
    return payment


# ---------------------------------------------------------------- payments and refunds


@router.get("/payments", response_model=PaymentAdminList)
async def payments(
    session: SessionDep,
    page: PageDep,
    status: Literal["paid", "failed"] | None = None,
    user_id: uuid.UUID | None = None,
):
    query = select(Payment)
    if status:
        query = query.where(Payment.status == status)
    if user_id:
        query = query.where(Payment.user_id == user_id)
    rows = list(
        await session.scalars(
            query.order_by(Payment.created_at.desc(), Payment.id).limit(page.limit).offset(page.offset)
        )
    )
    refunded = dict(
        (
            await session.execute(
                select(Refund.payment_id, func.sum(Refund.amount_minor))
                .where(Refund.payment_id.in_([p.id for p in rows]), Refund.status != "failed")
                .group_by(Refund.payment_id)
            )
        ).all()
    )
    items = [
        PaymentRow.model_validate(p).model_copy(update={"refunded_minor": int(refunded.get(p.id, 0))}) for p in rows
    ]
    return {"items": items, "total": await _total(session, query)}


@router.get("/refunds", response_model=RefundList)
async def refunds(session: SessionDep, page: PageDep, status: str | None = None):
    query = select(Refund)
    if status:
        query = query.where(Refund.status == status)
    rows = await session.scalars(
        query.order_by(Refund.created_at.desc(), Refund.id).limit(page.limit).offset(page.offset)
    )
    return {"items": list(rows), "total": await _total(session, query)}


@router.post("/refunds", response_model=RefundOut, status_code=201)
async def refund(data: RefundIn, admin: AdminUser, session: SessionDep):
    """Sends money back. It does not cancel the subscription; use the cancel action for that.
    Status "unknown" means the provider did not answer: check its dashboard before trying again."""
    return await billing.refund(session, admin.id, data.payment_id, amount_minor=data.amount_minor, reason=data.reason)


# ---------------------------------------------------------------- audit


@router.get("/audit", response_model=AuditList)
async def audit_log(
    session: SessionDep,
    page: PageDep,
    action: str | None = None,
    actor_id: uuid.UUID | None = None,
    target: str | None = None,
    since: AwareDatetime | None = None,
    until: AwareDatetime | None = None,
):
    query = select(AuditLog, User.email).outerjoin(User, User.id == AuditLog.actor_id)
    if action:
        query = query.where(AuditLog.action.startswith(action, autoescape=True))
    if actor_id:
        query = query.where(AuditLog.actor_id == actor_id)
    if target:
        query = query.where(AuditLog.target == target)
    if since:
        query = query.where(AuditLog.created_at >= since)
    if until:
        query = query.where(AuditLog.created_at < until)
    total = await _total(session, query.with_only_columns(AuditLog.id))
    rows = (
        await session.execute(
            query.order_by(AuditLog.created_at.desc(), AuditLog.id).limit(page.limit).offset(page.offset)
        )
    ).all()
    return {
        "items": [AuditRow.model_validate(a).model_copy(update={"actor_email": e}) for a, e in rows],
        "total": total,
    }
