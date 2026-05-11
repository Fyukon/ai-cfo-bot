"""Financial reports: SQL-based calculations, XLSX export, AI summaries."""

import io
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import func, select, case
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import (
    Business,
    Category,
    Counterparty,
    Debt,
    Report,
    Transaction,
    User,
)


# ──────────────────────────────────────────────
# Report calculations (pure SQL)
# ──────────────────────────────────────────────


async def get_period_dates(
    period: str, reference_date: date | None = None
) -> tuple[date, date]:
    """Get start/end dates for a period."""
    today = reference_date or date.today()

    if period == "day":
        return today, today
    elif period == "week":
        # Monday to Sunday
        weekday = today.weekday()
        start = today - timedelta(days=weekday)
        end = start + timedelta(days=6)
        return start, end
    elif period == "month":
        start = today.replace(day=1)
        # Last day of month
        if today.month == 12:
            end = today.replace(year=today.year + 1, month=1, day=1) - timedelta(days=1)
        else:
            end = today.replace(month=today.month + 1, day=1) - timedelta(days=1)
        return start, end
    else:
        raise ValueError(f"Unknown period: {period}")


async def calculate_summary(
    db: AsyncSession,
    business_id: UUID,
    period: str = "month",
) -> dict[str, Any]:
    """Calculate financial summary: income, expense, profit, debts."""
    start_date, end_date = await get_period_dates(period)

    # Income total
    income_result = await db.execute(
        select(func.coalesce(func.sum(Transaction.amount), 0))
        .where(
            Transaction.business_id == business_id,
            Transaction.type == "income",
            Transaction.status == "confirmed",
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
        )
    )
    income_total: Decimal = income_result.scalar() or Decimal("0")

    # Expense total
    expense_result = await db.execute(
        select(func.coalesce(func.sum(Transaction.amount), 0))
        .where(
            Transaction.business_id == business_id,
            Transaction.type == "expense",
            Transaction.status == "confirmed",
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
        )
    )
    expense_total: Decimal = expense_result.scalar() or Decimal("0")

    # Profit
    profit = income_total - expense_total

    # Expenses by category
    cat_result = await db.execute(
        select(
            Category.name,
            func.coalesce(func.sum(Transaction.amount), 0).label("total"),
        )
        .join(Transaction, Transaction.category_id == Category.id)
        .where(
            Transaction.business_id == business_id,
            Transaction.type == "expense",
            Transaction.status == "confirmed",
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
        )
        .group_by(Category.name)
        .order_by(func.sum(Transaction.amount).desc())
    )
    expenses_by_category = [
        {"category": row.name, "amount": float(row.total)}
        for row in cat_result
    ]

    # Top expense category
    top_expense_category = expenses_by_category[0] if expenses_by_category else None

    # Income by counterparty
    inc_result = await db.execute(
        select(
            Counterparty.name,
            func.coalesce(func.sum(Transaction.amount), 0).label("total"),
        )
        .join(Transaction, Transaction.counterparty_id == Counterparty.id)
        .where(
            Transaction.business_id == business_id,
            Transaction.type == "income",
            Transaction.status == "confirmed",
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
        )
        .group_by(Counterparty.name)
        .order_by(func.sum(Transaction.amount).desc())
        .limit(5)
    )
    income_by_counterparty = [
        {"counterparty": row.name, "amount": float(row.total)}
        for row in inc_result
    ]

    # Open debts
    debts_result = await db.execute(
        select(
            func.coalesce(func.sum(Debt.amount), 0)
        ).where(
            Debt.business_id == business_id,
            Debt.status == "open",
        )
    )
    open_debts: Decimal = debts_result.scalar() or Decimal("0")

    # Count of open debts
    debts_count_result = await db.execute(
        select(func.count(Debt.id)).where(
            Debt.business_id == business_id,
            Debt.status == "open",
        )
    )
    debts_count: int = debts_count_result.scalar() or 0

    # Cashflow risk indicator (simple: open debts > profit = warning)
    cashflow_warning = False
    if profit > 0 and open_debts > profit:
        cashflow_warning = True

    return {
        "period": period,
        "period_start": start_date.isoformat(),
        "period_end": end_date.isoformat(),
        "income_total": float(income_total),
        "expense_total": float(expense_total),
        "profit": float(profit),
        "expenses_by_category": expenses_by_category,
        "top_expense_category": top_expense_category,
        "income_by_counterparty": income_by_counterparty,
        "open_debts": float(open_debts),
        "debts_count": debts_count,
        "cashflow_warning": cashflow_warning,
    }


# ──────────────────────────────────────────────
# XLSX Export
# ──────────────────────────────────────────────


async def export_transactions_xlsx(
    db: AsyncSession,
    business_id: UUID,
    start_date: date | None = None,
    end_date: date | None = None,
) -> bytes:
    """Generate XLSX file with transactions and summary."""
    # Fetch transactions
    query = (
        select(Transaction)
        .where(
            Transaction.business_id == business_id,
            Transaction.status == "confirmed",
        )
        .order_by(Transaction.transaction_date.desc())
    )
    if start_date:
        query = query.where(Transaction.transaction_date >= start_date)
    if end_date:
        query = query.where(Transaction.transaction_date <= end_date)

    result = await db.execute(query)
    transactions = result.scalars().all()

    # Fetch category names for IDs
    cat_result = await db.execute(
        select(Category).where(Category.business_id == business_id)
    )
    categories = {c.id: c.name for c in cat_result}

    # Fetch counterparty names
    cp_result = await db.execute(
        select(Counterparty).where(Counterparty.business_id == business_id)
    )
    counterparties = {c.id: c.name for c in cp_result}

    # Create workbook
    wb = openpyxl.Workbook()

    # Styles
    header_font = Font(bold=True, color="FFFFFF", size=11)
    header_fill = PatternFill(start_color="2563EB", end_color="2563EB", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center")
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )
    income_font = Font(color="16A34A", bold=True)
    expense_font = Font(color="DC2626", bold=True)
    number_format = '#,##0.00'

    # ── Sheet 1: Transactions ──
    ws_tx = wb.active
    ws_tx.title = "Операции"

    headers = [
        "Дата", "Тип", "Сумма", "Валюта", "Категория",
        "Контрагент", "Комментарий", "Источник",
    ]
    col_widths = [14, 12, 16, 10, 20, 20, 30, 16]

    for col_idx, (header, width) in enumerate(zip(headers, col_widths), 1):
        cell = ws_tx.cell(row=1, column=col_idx, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = thin_border
        ws_tx.column_dimensions[get_column_letter(col_idx)].width = width

    total_income = Decimal("0")
    total_expense = Decimal("0")

    for row_idx, tx in enumerate(transactions, 2):
        values = [
            tx.transaction_date.isoformat() if tx.transaction_date else "",
            "Доход" if tx.type == "income" else "Расход",
            float(tx.amount),
            tx.currency,
            categories.get(tx.category_id, "—"),
            counterparties.get(tx.counterparty_id, "—"),
            tx.comment or "",
            "Ручной ввод" if tx.source == "manual_text" else (
                "Импорт" if tx.source == "file_import" else "Админ"
            ),
        ]

        for col_idx, value in enumerate(values, 1):
            cell = ws_tx.cell(row=row_idx, column=col_idx, value=value)
            cell.border = thin_border
            if col_idx == 2:  # Type column
                cell.font = income_font if tx.type == "income" else expense_font
            if col_idx == 3:  # Amount column
                cell.number_format = number_format
                cell.font = income_font if tx.type == "income" else expense_font

        if tx.type == "income":
            total_income += tx.amount
        else:
            total_expense += tx.amount

    # Add total row
    total_row = len(transactions) + 2
    bold_font = Font(bold=True, size=11)

    ws_tx.cell(row=total_row, column=1, value="ИТОГО").font = bold_font
    total_income_cell = ws_tx.cell(row=total_row, column=3, value=float(total_income))
    total_income_cell.font = income_font
    total_income_cell.number_format = number_format
    total_income_cell.border = thin_border

    total_expense_cell = ws_tx.cell(
        row=total_row + 1, column=3, value=float(total_expense)
    )
    total_expense_cell.font = expense_font
    total_expense_cell.number_format = number_format
    total_expense_cell.border = thin_border

    profit_cell = ws_tx.cell(
        row=total_row + 2, column=3, value=float(total_income - total_expense)
    )
    profit_cell.font = Font(bold=True, color="2563EB", size=11)
    profit_cell.number_format = number_format
    profit_cell.border = thin_border

    # ── Sheet 2: Summary ──
    ws_summary = wb.create_sheet("Сводка")

    summary_data = [
        ("Показатель", "Значение"),
        ("Доходы", f"{float(total_income):,.2f} ₽"),
        ("Расходы", f"{float(total_expense):,.2f} ₽"),
        ("Прибыль", f"{float(total_income - total_expense):,.2f} ₽"),
        ("", ""),
        ("Всего операций", str(len(transactions))),
        ("Период", f"{start_date or '—'} — {end_date or '—'}"),
    ]

    for row_idx, (label, value) in enumerate(summary_data, 1):
        cell_a = ws_summary.cell(row=row_idx, column=1, value=label)
        cell_b = ws_summary.cell(row=row_idx, column=2, value=value)
        if row_idx == 1:
            cell_a.font = header_font
            cell_a.fill = header_fill
            cell_b.font = header_font
            cell_b.fill = header_fill
        cell_a.border = thin_border
        cell_b.border = thin_border

    ws_summary.column_dimensions["A"].width = 20
    ws_summary.column_dimensions["B"].width = 25

    # Save to bytes
    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()


# ──────────────────────────────────────────────
# Recent transactions
# ──────────────────────────────────────────────


async def get_recent_transactions(
    db: AsyncSession,
    business_id: UUID,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Get recent confirmed transactions with category names."""
    result = await db.execute(
        select(Transaction)
        .where(
            Transaction.business_id == business_id,
            Transaction.status == "confirmed",
        )
        .order_by(Transaction.transaction_date.desc(), Transaction.created_at.desc())
        .limit(limit)
    )
    transactions = result.scalars().all()

    # Collect category IDs
    cat_ids = {tx.category_id for tx in transactions if tx.category_id}
    cat_result = await db.execute(
        select(Category).where(Category.id.in_(cat_ids))
    ) if cat_ids else None
    cat_map = {c.id: c.name for c in (cat_result.scalars().all() if cat_result else [])}

    cp_ids = {tx.counterparty_id for tx in transactions if tx.counterparty_id}
    cp_result = await db.execute(
        select(Counterparty).where(Counterparty.id.in_(cp_ids))
    ) if cp_ids else None
    cp_map = {c.id: c.name for c in (cp_result.scalars().all() if cp_result else [])}

    return [
        {
            "id": str(tx.id),
            "type": tx.type,
            "amount": float(tx.amount),
            "currency": tx.currency,
            "category": cat_map.get(tx.category_id, "—"),
            "counterparty": cp_map.get(tx.counterparty_id, "—"),
            "date": tx.transaction_date.isoformat(),
            "comment": tx.comment,
        }
        for tx in transactions
    ]


# ──────────────────────────────────────────────
# Period comparison
# ──────────────────────────────────────────────


async def compare_periods(
    db: AsyncSession,
    business_id: UUID,
    period: str = "month",
    periods_back: int = 1,
) -> dict[str, Any]:
    """Compare current period with previous period. Returns deltas."""
    start_current, end_current = await get_period_dates(period)

    # Previous period
    if period == "day":
        start_prev = start_current - timedelta(days=1)
        end_prev = start_prev
    elif period == "week":
        start_prev = start_current - timedelta(days=7)
        end_prev = end_current - timedelta(days=7)
    elif period == "month":
        start_prev = (start_current.replace(day=1) - timedelta(days=1)).replace(day=1)
        end_prev = start_current - timedelta(days=1)

    current = await _period_totals(db, business_id, start_current, end_current)
    previous = await _period_totals(db, business_id, start_prev, end_prev)

    def _delta(curr: float, prev: float) -> dict:
        diff = curr - prev
        pct = round((diff / prev) * 100, 1) if prev != 0 else 0
        return {"amount": round(diff, 2), "percent": pct}

    income_curr, expense_curr = current
    income_prev, expense_prev = previous
    profit_curr = income_curr - expense_curr
    profit_prev = income_prev - expense_prev

    return {
        "period": period,
        "current": {"start": start_current.isoformat(), "end": end_current.isoformat(),
                     "income": round(income_curr, 2), "expense": round(expense_curr, 2),
                     "profit": round(profit_curr, 2)},
        "previous": {"start": start_prev.isoformat(), "end": end_prev.isoformat(),
                      "income": round(income_prev, 2), "expense": round(expense_prev, 2),
                      "profit": round(profit_prev, 2)},
        "delta": {
            "income": _delta(income_curr, income_prev),
            "expense": _delta(expense_curr, expense_prev),
            "profit": _delta(profit_curr, profit_prev),
        },
    }


async def _period_totals(
    db: AsyncSession, business_id: UUID, start: date, end: date
) -> tuple[float, float]:
    """Get income and expense totals for a date range."""
    income_result = await db.execute(
        select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.business_id == business_id,
            Transaction.type == "income", Transaction.status == "confirmed",
            Transaction.transaction_date >= start, Transaction.transaction_date <= end))
    expense_result = await db.execute(
        select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.business_id == business_id,
            Transaction.type == "expense", Transaction.status == "confirmed",
            Transaction.transaction_date >= start, Transaction.transaction_date <= end))
    return float(income_result.scalar() or 0), float(expense_result.scalar() or 0)


def _fmt(val: float) -> str:
    return f"{val:,.0f} ₽".replace(",", " ")


# ──────────────────────────────────────────────
# Anomaly detection
# ──────────────────────────────────────────────


async def detect_anomalies(
    db: AsyncSession,
    business_id: UUID,
) -> dict[str, Any]:
    """Detect financial anomalies: category spikes, unusual amounts, margin drops."""
    anomalies: list[dict] = []

    # 1. Category spikes: compare current month vs last month
    today = date.today()
    start_curr = today.replace(day=1)
    start_prev = (start_curr - timedelta(days=1)).replace(day=1)
    end_prev = start_curr - timedelta(days=1)

    # Per-category expense comparison
    cat_result = await db.execute(
        select(Category.name, Category.type,
               func.coalesce(func.sum(
                   case((Transaction.transaction_date >= start_curr, Transaction.amount), else_=0)), 0).label("curr"),
               func.coalesce(func.sum(
                   case((Transaction.transaction_date < start_curr, Transaction.amount), else_=0)), 0).label("prev"))
        .join(Transaction, Transaction.category_id == Category.id)
        .where(Transaction.business_id == business_id, Transaction.status == "confirmed",
               Transaction.transaction_date >= start_prev)
        .group_by(Category.name, Category.type)
        .having(func.sum(Transaction.amount) > 0))

    for row in cat_result:
        curr, prev = float(row.curr), float(row.prev)
        if prev > 0 and curr > 0:
            change_pct = ((curr - prev) / prev) * 100
            if change_pct > 30:
                anomalies.append({
                    "type": "category_spike",
                    "category": row.name,
                    "category_type": row.type,
                    "current_month": round(curr, 2),
                    "previous_month": round(prev, 2),
                    "change_pct": round(change_pct, 1),
                    "message": f"Расходы на «{row.name}» выросли на {change_pct:.0f}% по сравнению с прошлым месяцем ({_fmt(prev)} → {_fmt(curr)})",
                })

    # 2. Unusually large single expenses (> 3x average for that category)
    avg_result = await db.execute(
        select(Category.name, func.avg(Transaction.amount), func.max(Transaction.amount))
        .join(Transaction, Transaction.category_id == Category.id)
        .where(Transaction.business_id == business_id, Transaction.type == "expense",
               Transaction.status == "confirmed")
        .group_by(Category.name))

    for row in avg_result:
        avg_amt = float(row[1] or 0)
        max_amt = float(row[2] or 0)
        if avg_amt > 0 and max_amt > avg_amt * 3:
            anomalies.append({
                "type": "unusual_amount",
                "category": row.name,
                "max_amount": round(max_amt, 2),
                "avg_amount": round(avg_amt, 2),
                "message": f"В категории «{row.name}» есть нетипично крупный расход: {_fmt(max_amt)} (средний: {_fmt(avg_amt)})",
            })

    # 3. Margin drop: profit margin negative or below 10%
    start_month, end_month = await get_period_dates("month")
    inc, exp = await _period_totals(db, business_id, start_month, end_month)
    if inc > 0:
        margin = ((inc - exp) / inc) * 100
        if margin < 10:
            anomalies.append({
                "type": "margin_warning",
                "margin_pct": round(margin, 1),
                "income": round(inc, 2),
                "expense": round(exp, 2),
                "message": f"Маржинальность низкая: {margin:.1f}%. Доход: {_fmt(inc)}, расход: {_fmt(exp)}. Проверьте, не растут ли издержки.",
            })

    return {
        "anomalies": anomalies,
        "count": len(anomalies),
        "checked_at": today.isoformat(),
    }


def _fmt(val: float) -> str:
    return f"{val:,.0f} ₽".replace(",", " ")


# ──────────────────────────────────────────────
# Save report to DB
# ──────────────────────────────────────────────


async def save_report(
    db: AsyncSession,
    business_id: UUID,
    period_type: str,
    summary: dict[str, Any],
    ai_summary: str | None = None,
) -> Report:
    """Save a generated report to the database."""
    report = Report(
        business_id=business_id,
        period_type=period_type,
        period_start=date.fromisoformat(summary["period_start"]),
        period_end=date.fromisoformat(summary["period_end"]),
        income_total=Decimal(str(summary["income_total"])),
        expense_total=Decimal(str(summary["expense_total"])),
        profit=Decimal(str(summary["profit"])),
        ai_summary=ai_summary,
    )
    db.add(report)
    await db.flush()
    return report
