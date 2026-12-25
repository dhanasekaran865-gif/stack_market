from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Auction, Bid, Category, Group, Purchase, Team, Transaction, ensure_utc


def build_event_summary(db: Session, group_id: Optional[int] = None) -> Dict[str, Any]:
    t_q = db.query(func.count(Team.id))
    g_q = db.query(func.count(Group.id))
    c_a_q = db.query(func.count(Auction.id)).filter(Auction.status == "closed")
    a_a_q = db.query(func.count(Auction.id)).filter(Auction.status.in_(["live", "paused"]))
    s_q = db.query(func.coalesce(func.sum(Purchase.winning_amount), 0))
    b_q = db.query(func.count(Bid.id))
    p_q = db.query(func.count(Purchase.id))

    if group_id is not None:
        t_q = t_q.filter(Team.group_id == group_id)
        g_q = g_q.filter(Group.id == group_id)
        c_a_q = c_a_q.filter(Auction.group_id == group_id)
        a_a_q = a_a_q.filter(Auction.group_id == group_id)
        s_q = s_q.filter(Purchase.group_id == group_id)
        b_q = b_q.join(Auction, Bid.auction_id == Auction.id).filter(Auction.group_id == group_id)
        p_q = p_q.filter(Purchase.group_id == group_id)

    total_teams = t_q.scalar() or 0
    total_groups = g_q.scalar() or 0
    total_categories = db.query(func.count(Category.id)).scalar() or 0
    completed_auctions = c_a_q.scalar() or 0
    active_auctions = a_a_q.scalar() or 0
    total_spent = s_q.scalar() or 0
    total_bids = b_q.scalar() or 0
    total_purchases = p_q.scalar() or 0

    return {
        "total_teams": total_teams,
        "total_groups": total_groups,
        "teams_per_group": round(total_teams / total_groups, 1) if total_groups else 0,
        "total_categories": total_categories,
        "active_auction_rooms": active_auctions,
        "completed_auctions": completed_auctions,
        "total_stack_coins_spent": int(total_spent),
        "total_bids": total_bids,
        "total_purchases": total_purchases,
    }


def build_team_reports(db: Session) -> List[Dict[str, Any]]:
    categories = db.query(Category).order_by(Category.sequence_number.asc()).all()
    teams = db.query(Team).order_by(Team.group_id.asc(), Team.team_code.asc()).all()
    purchases = db.query(Purchase).all()
    by_team: Dict[int, Dict[int, Purchase]] = {}
    for p in purchases:
        by_team.setdefault(p.team_id, {})[p.category_id] = p

    reports: List[Dict[str, Any]] = []
    for t in teams:
        t_purchases = by_team.get(t.id, {})
        items = []
        total_exp = 0
        for cat in categories:
            p = t_purchases.get(cat.id)
            if p:
                total_exp += p.winning_amount
                items.append(
                    {
                        "category_code": cat.code,
                        "category_name": cat.name,
                        "product_name": p.product.product_name if p.product else "-",
                        "winning_amount": p.winning_amount,
                        "allocation_type": p.allocation_type,
                    }
                )
            else:
                items.append(
                    {
                        "category_code": cat.code,
                        "category_name": cat.name,
                        "product_name": None,
                        "winning_amount": 0,
                        "allocation_type": None,
                    }
                )
        reports.append(
            {
                "team_id": t.id,
                "team_code": t.team_code,
                "team_name": t.team_name,
                "group_code": t.group.group_code if t.group else "",
                "group_name": t.group.group_name if t.group else "",
                "starting_budget": t.starting_budget,
                "total_expenditure": total_exp,
                "remaining_balance": t.wallet_balance,
                "purchased_count": len(t_purchases),
                "total_categories": len(categories),
                "completion_status": "Complete" if len(t_purchases) == len(categories) and len(categories) > 0 else "In Progress",
                "stacks": items,
            }
        )
    return reports


def build_group_reports(db: Session) -> List[Dict[str, Any]]:
    groups = db.query(Group).order_by(Group.group_code.asc()).all()
    results = []
    for g in groups:
        team_count = db.query(func.count(Team.id)).filter(Team.group_id == g.id).scalar() or 0
        completed_auctions = (
            db.query(func.count(Auction.id))
            .filter(Auction.group_id == g.id, Auction.status == "closed")
            .scalar()
            or 0
        )
        total_exp = (
            db.query(func.coalesce(func.sum(Purchase.winning_amount), 0))
            .filter(Purchase.group_id == g.id)
            .scalar()
            or 0
        )
        purchases = (
            db.query(Purchase)
            .filter(Purchase.group_id == g.id)
            .order_by(Purchase.category_id.asc(), Purchase.created_at.asc())
            .all()
        )
        duration_min = None
        if g.started_at and g.completed_at:
            duration_min = round((ensure_utc(g.completed_at) - ensure_utc(g.started_at)).total_seconds() / 60, 2)

        results.append(
            {
                "group_id": g.id,
                "group_code": g.group_code,
                "group_name": g.group_name,
                "status": g.status,
                "total_teams": team_count,
                "completed_categories_count": g.completed_categories_count,
                "completed_auctions": completed_auctions,
                "total_expenditure": int(total_exp),
                "duration_minutes": duration_min,
                "purchases": [
                    {
                        "team_code": p.team.team_code if p.team else "",
                        "team_name": p.team.team_name if p.team else "",
                        "category_name": p.category.name if p.category else "",
                        "product_name": p.product.product_name if p.product else "",
                        "winning_amount": p.winning_amount,
                        "allocation_type": p.allocation_type,
                    }
                    for p in purchases
                ],
            }
        )
    return results


def export_teams_csv(db: Session) -> bytes:
    categories = db.query(Category).order_by(Category.sequence_number.asc()).all()
    team_reports = build_team_reports(db)
    out = io.StringIO()
    writer = csv.writer(out)
    header = ["Team ID", "Team Name", "Group", "Starting Budget (SC)"]
    for cat in categories:
        header.append(f"{cat.code} ({cat.name})")
        header.append(f"{cat.code} Price (SC)")
    header.extend(["Total Expenditure (SC)", "Remaining Balance (SC)", "Completed", "Status"])
    writer.writerow(header)

    for r in team_reports:
        row = [r["team_code"], r["team_name"], r["group_name"], r["starting_budget"]]
        for s in r["stacks"]:
            row.append(s["product_name"] or "-")
            row.append(s["winning_amount"])
        row.extend([r["total_expenditure"], r["remaining_balance"], f"{r['purchased_count']}/{r['total_categories']}", r["completion_status"]])
        writer.writerow(row)
    return out.getvalue().encode("utf-8-sig")


def export_teams_excel(db: Session) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Team Summary"
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="38BDF8", bold=True)

    categories = db.query(Category).order_by(Category.sequence_number.asc()).all()
    team_reports = build_team_reports(db)
    headers = ["Team ID", "Team Name", "Group", "Starting Budget"]
    for c in categories:
        headers.append(f"{c.code}")
        headers.append(f"{c.code} SC")
    headers.extend(["Total Spent", "Remaining SC", "Status"])
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for r in team_reports:
        row = [r["team_code"], r["team_name"], r["group_name"], r["starting_budget"]]
        for s in r["stacks"]:
            row.append(s["product_name"] or "-")
            row.append(s["winning_amount"])
        row.extend([r["total_expenditure"], r["remaining_balance"], r["completion_status"]])
        ws.append(row)

    # Group Summary Sheet
    ws_g = wb.create_sheet("Group Summary")
    g_headers = ["Group", "Status", "Teams", "Completed Categories", "Completed Auctions", "Total Expenditure (SC)", "Duration (min)"]
    ws_g.append(g_headers)
    for col_idx in range(1, len(g_headers) + 1):
        cell = ws_g.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
    for gr in build_group_reports(db):
        ws_g.append([gr["group_name"], gr["status"], gr["total_teams"], gr["completed_categories_count"], gr["completed_auctions"], gr["total_expenditure"], gr["duration_minutes"] or "-"])

    # Transactions Audit Sheet
    ws_t = wb.create_sheet("Transactions")
    t_headers = ["TX ID", "Team ID", "Type", "Amount (SC)", "Balance After (SC)", "Reference", "Description", "Timestamp"]
    ws_t.append(t_headers)
    for col_idx in range(1, len(t_headers) + 1):
        cell = ws_t.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
    for tx in db.query(Transaction).order_by(Transaction.id.asc()).all():
        ws_t.append([
            tx.id,
            tx.team.team_code if tx.team else "",
            tx.transaction_type,
            tx.amount,
            tx.balance_after,
            tx.reference_id or "",
            tx.description,
            str(tx.created_at),
        ])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_event_pdf(db: Session) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=24, rightMargin=24, topMargin=24, bottomMargin=24)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("SMTitle", parent=styles["Title"], textColor=colors.HexColor("#0B1120"), fontSize=18)
    sub_style = ParagraphStyle("SMSub", parent=styles["Normal"], textColor=colors.HexColor("#475569"), fontSize=9)

    elements = [
        Paragraph("STACK MARKET — Official Event Auction Report", title_style),
        Paragraph(f"Bid Smart. Build Better. Think Beyond.  |  Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", sub_style),
        Spacer(1, 12),
    ]

    summary = build_event_summary(db)
    sum_table = Table(
        [
            ["Total Teams", "Groups", "Categories", "Completed Auctions", "Total Spent (SC)", "Total Bids"],
            [summary["total_teams"], summary["total_groups"], summary["total_categories"], summary["completed_auctions"], summary["total_stack_coins_spent"], summary["total_bids"]],
        ],
        repeatRows=1,
    )
    sum_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#38BDF8")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("PADDING", (0, 0), (-1, -1), 6),
        ])
    )
    elements.extend([sum_table, Spacer(1, 16)])

    team_reports = build_team_reports(db)
    rows = [["Team ID", "Team Name", "Group", "Spent (SC)", "Balance (SC)", "Stacks", "Status"]]
    for r in team_reports:
        rows.append([
            r["team_code"],
            r["team_name"],
            r["group_code"],
            str(r["total_expenditure"]),
            str(r["remaining_balance"]),
            f"{r['purchased_count']}/{r['total_categories']}",
            r["completion_status"],
        ])
    t = Table(rows, repeatRows=1)
    t.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("PADDING", (0, 0), (-1, -1), 4),
        ])
    )
    elements.append(t)
    doc.build(elements)
    return buf.getvalue()


def export_team_stack_pdf(db: Session, team: Team) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("STACK MARKET — Permitted Technology Stack Certificate", styles["Title"]),
        Spacer(1, 8),
        Paragraph(f"<b>Team:</b> {team.team_name} ({team.team_code}) &nbsp;|&nbsp; <b>Group:</b> {team.group.group_name}", styles["Normal"]),
        Paragraph(f"<b>Starting Budget:</b> {team.starting_budget} SC &nbsp;|&nbsp; <b>Remaining Balance:</b> {team.wallet_balance} SC &nbsp;|&nbsp; <b>Total Spent:</b> {team.starting_budget - team.wallet_balance} SC", styles["Normal"]),
        Spacer(1, 14),
    ]
    categories = db.query(Category).order_by(Category.sequence_number.asc()).all()
    p_map = {p.category_id: p for p in db.query(Purchase).filter(Purchase.team_id == team.id).all()}
    rows = [["Category", "Purchased Technology", "Price (SC)", "Type"]]
    for cat in categories:
        p = p_map.get(cat.id)
        rows.append([
            f"{cat.code}: {cat.name}",
            p.product.product_name if p and p.product else "Not Purchased",
            str(p.winning_amount) if p else "-",
            p.allocation_type if p else "-",
        ])
    table = Table(rows, repeatRows=1, colWidths=[180, 190, 75, 80])
    table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#38BDF8")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("PADDING", (0, 0), (-1, -1), 6),
        ])
    )
    elements.append(table)
    doc.build(elements)
    return buf.getvalue()
