"""add performance indexes and category unique constraint

Revision ID: 0003
Revises: 0002
Create Date: 2026-05-14
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_transactions_biz_date", "transactions", ["business_id", "transaction_date"])
    op.create_index("ix_transactions_biz_type_date", "transactions", ["business_id", "type", "transaction_date"])
    op.create_index("ix_transactions_status", "transactions", ["status"])
    op.create_index("ix_debts_biz_status", "debts", ["business_id", "status"])
    op.create_index("ix_categories_business_id", "categories", ["business_id"])
    op.create_index("ix_counterparties_business_id", "counterparties", ["business_id"])
    op.create_index("ix_reports_business_id", "reports", ["business_id"])
    op.create_index("ix_ai_processing_logs_business_id", "ai_processing_logs", ["business_id"])
    op.create_index("ix_ai_processing_logs_user_id", "ai_processing_logs", ["user_id"])
    op.create_index("ix_business_members_business_id", "business_members", ["business_id"])
    op.create_index("ix_business_members_user_id", "business_members", ["user_id"])

    op.create_unique_constraint("uq_category_name", "categories", ["business_id", "name"])
    op.create_unique_constraint("uq_business_member", "business_members", ["business_id", "user_id"])


def downgrade() -> None:
    op.drop_constraint("uq_business_member", "business_members", type_="unique")
    op.drop_constraint("uq_category_name", "categories", type_="unique")

    op.drop_index("ix_business_members_user_id", table_name="business_members")
    op.drop_index("ix_business_members_business_id", table_name="business_members")
    op.drop_index("ix_ai_processing_logs_user_id", table_name="ai_processing_logs")
    op.drop_index("ix_ai_processing_logs_business_id", table_name="ai_processing_logs")
    op.drop_index("ix_reports_business_id", table_name="reports")
    op.drop_index("ix_counterparties_business_id", table_name="counterparties")
    op.drop_index("ix_categories_business_id", table_name="categories")
    op.drop_index("ix_debts_biz_status", table_name="debts")
    op.drop_index("ix_transactions_status", table_name="transactions")
    op.drop_index("ix_transactions_biz_type_date", table_name="transactions")
    op.drop_index("ix_transactions_biz_date", table_name="transactions")
