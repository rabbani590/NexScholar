"""List the V2 features on the Premium plan, unless an administrator has already changed its text

Revision ID: 0011
Revises: 0010
"""

import json

import sqlalchemy as sa

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

ADDED = [
    "Multi-Paper Analysis",
    "Research Knowledge Graph",
    "Research Gap Discovery",
    "AI Research Team",
    "Thesis Studio",
    "Supervisor and team collaboration",
    "PhD Journey Planner",
    "Journal Finder",
    "Proposal Builder",
    "Viva Simulator",
    "Reproducibility Lab",
    "Evidence Intelligence",
    "Research Health",
    "Research Alerts"
]
LAST = "Monthly AI usage allowance"
OLD = [
    "All 34 research skills",
    "Eight research disciplines",
    "AI research assistant",
    "Literature review intelligence",
    "Research paper analysis",
    "Research methodology",
    "Statistical analysis",
    "Systematic review",
    "Meta-analysis",
    "Qualitative analysis",
    "Citation verification",
    "Thesis development",
    "Research project management",
    "Document intelligence",
    "Evidence traceability",
    "Research exports",
    "Persistent project history",
    "Monthly AI usage allowance"
]


def _swap(old: list[str], new: list[str]) -> None:
    op.get_bind().execute(
        sa.text("update billing_plans set features = cast(:new as jsonb) where code = 'premium_researcher' and features = cast(:old as jsonb)"),
        {"new": json.dumps(new), "old": json.dumps(old)},
    )


def upgrade() -> None:
    _swap(OLD, [*OLD[:-1], *ADDED, LAST])


def downgrade() -> None:
    _swap([*OLD[:-1], *ADDED, LAST], OLD)
