"""Deterministic local demo response provider for the diagnostic chat endpoint.

The primary CopilotKit path uses the Agent graph and shared task/capability
owners. This module is deliberately isolated because the direct ``/api/chat``
route is diagnostic-only and does not create browser actions or transfer drafts.
"""

from __future__ import annotations

import json

from services.agent_runtime.capability_execution import execute_read_capability


async def run_demo_chat(message: str) -> tuple[str, list[str]]:
    """Run the deterministic synthetic-data demo chat path without an external model."""
    lower = message.lower()
    if any(term in lower for term in ("balance", "account", "accounts", "money", "how much")):
        envelope = json.loads(await execute_read_capability("list_customer_accounts"))
        if envelope.get("outcome") not in {"SUCCESS", "EMPTY"}:
            return (
                "I couldn't retrieve your account information just now. Please try again.",
                ["list_customer_accounts"],
            )
        accounts = envelope["data"]
        lines = [
            f"• **{a['account_name']}** · {a['currency']} {int(a['balance_minor']) / 100:,.2f}"
            for a in accounts
        ]
        summary = "\n".join(lines) if lines else "No accounts were returned."
        return (
            "Here is your current account overview from the banking capability service:\n\n"
            + summary,
            ["list_customer_accounts"],
        )
    transfer_history_query = any(
        phrase in lower
        for phrase in (
            "did my",
            "has my",
            "was my",
            "was that transfer",
            "recent transfer",
            "completed transfer",
            "settled transfer",
            "transfer history",
            "payment status",
            "transfer status",
            "check the transfer",
            "was the transfer",
            "did the transfer",
            "go through",
            "went through",
        )
    )
    transaction_query = any(
        term in lower
        for term in ("transaction", "spending", "spent", "activity", "recent", "history")
    )
    if transfer_history_query or transaction_query:
        envelope = json.loads(
            await execute_read_capability("get_recent_transactions", {"limit": 6})
        )
        if envelope.get("outcome") not in {"SUCCESS", "EMPTY"}:
            return (
                "I couldn't retrieve your recent transactions just now. Please try again.",
                ["get_recent_transactions"],
            )
        rows = envelope["data"]
        lines = []
        for row in rows:
            sign = "+" if int(row["amount_minor"]) >= 0 else "−"
            amount = abs(int(row["amount_minor"])) / 100
            lines.append(
                f"• **{row['description']}** · {sign}{row['currency']} "
                f"{amount:,.2f} · {row['status']}"
            )
        summary = "\n".join(lines) if lines else "No transactions found."
        return "Here are your latest transactions:\n\n" + summary, ["get_recent_transactions"]
    if any(term in lower for term in ("transfer", "send", "pay", "payment")):
        return (
            "I can help you prepare a transfer, but I cannot execute it from chat. "
            "Open **New transfer**, review the exact recipient and amount, then complete "
            "the clearly labelled demo approval step. The synthetic payment will be "
            "handled by a Temporal workflow.",
            [],
        )
    return (
        "Welcome to ORAIflow. I can look up your accounts, balances and recent transactions "
        "through the mandatory MCP banking interface. I can also guide you through a "
        "separately confirmed demo transfer. Try asking **“Show my balances”** or "
        "**“What are my recent transactions?”**",
        [],
    )
