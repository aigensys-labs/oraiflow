"""Static source contracts for the AG-UI demo adapter.

These checks intentionally do not import the optional LangGraph/AG-UI runtime,
so adapter ownership regressions remain testable in lightweight environments.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT_PATH = ROOT / "services" / "agent_runtime" / "agent.py"
AGUI_PATH = ROOT / "services" / "agent_runtime" / "agui.py"


def _module(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_agui_imports_only_existing_agent_runtime_symbols():
    agent_tree = _module(AGENT_PATH)
    agui_tree = _module(AGUI_PATH)
    defined = {
        node.name
        for node in agent_tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    defined.update(
        target.id
        for node in agent_tree.body
        if isinstance(node, (ast.Assign, ast.AnnAssign))
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target])
        if isinstance(target, ast.Name)
    )

    missing = []
    for node in agui_tree.body:
        if not isinstance(node, ast.ImportFrom) or node.module != "services.agent_runtime.agent":
            continue
        for alias in node.names:
            if alias.name not in defined:
                missing.append(alias.name)

    assert missing == [], f"AG-UI imports deleted Agent symbols: {missing}"
    assert "resolve_contact_transfer_step" not in defined


def test_demo_agui_graph_uses_the_canonical_transfer_workflow_owner():
    tree = _module(AGUI_PATH)
    source = AGUI_PATH.read_text(encoding="utf-8")

    assert "_start_explicit_transfer_workflow(transfer_state, context)" in source
    assert "_handle_transfer_workflow(transfer_state, context)" in source
    # Keep the LangGraph/AG-UI conversation owner through the demo adapter's
    # local state copies. Dropping it causes unrelated threads to share a
    # fallback transfer-reservation scope.
    demo_builder = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "build_demo_agui_graph"
    )
    demo_respond = next(
        node
        for node in ast.walk(demo_builder)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "respond"
    )
    local_transfer_state = next(
        node
        for node in ast.walk(demo_builder)
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "transfer_state"
            for target in node.targets
        )
    )
    assert isinstance(local_transfer_state.value, ast.Dict)
    assert any(
        key is None and isinstance(value, ast.Name) and value.id == "state"
        for key, value in zip(local_transfer_state.value.keys, local_transfer_state.value.values)
    )
    assert any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "_with_runtime_thread_id"
        for node in ast.walk(demo_respond)
    )
    assert "resolve_contact_transfer_step" not in source

    # The demo adapter may execute only the two registered read operations
    # required by the canonical transfer state machine. Draft preparation is
    # returned to the browser as an editable frontend action.
    assert 'tool_name not in {"search_contacts", "list_customer_accounts"}' in source

    function_names = {
        node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    assert "build_demo_agui_graph" in function_names


def test_snapshot_recovery_policy_has_one_shared_owner():
    source = AGUI_PATH.read_text(encoding="utf-8")
    lifecycle = (ROOT / "services" / "agent_runtime" / "frontend_action_lifecycle.py").read_text(
        encoding="utf-8"
    )
    streaming_source = (ROOT / "services" / "agent_runtime" / "streaming.py").read_text(
        encoding="utf-8"
    )

    assert "frontend_action_lifecycle" in source
    assert "snapshot_recovery_tool_names as _snapshot_recovery_tool_names" in source
    assert (
        "snapshot_non_replayable_tool_call_names as _snapshot_non_replayable_tool_call_names"
        in source
    )
    assert "authorize_snapshot_frontend_action" in streaming_source
    assert 'execution.get("effect") == "ui_state_only"' in lifecycle
    assert 'execution.get("idempotent") is True' in lifecycle
    assert "validate_capability_input(capability_id, arguments)" in lifecycle
    assert "get_transfer_draft_request" in lifecycle
    assert 'reservation.get("status") != "pending"' in lifecycle
    assert 'str(reservation.get("turn_id", "")) != turn_id' in lifecycle
    assert "agui_transfer_draft_snapshot_owner_verified turn_id=%s" in streaming_source


def test_frontend_snapshot_lifecycle_is_contract_driven_and_fail_closed():
    from services.agent_runtime.frontend_action_lifecycle import (
        authorize_snapshot_frontend_action,
        snapshot_non_replayable_tool_call_names,
        snapshot_recovery_tool_names,
    )

    recovery = snapshot_recovery_tool_names()
    non_replayable = snapshot_non_replayable_tool_call_names()
    assert {"navigate_workspace", "select_account", "clear_account_selection"} <= recovery
    assert "prepare_transfer_draft" in recovery
    assert {
        "navigate_workspace",
        "select_account",
        "clear_account_selection",
        "prepare_transfer_draft",
    } <= non_replayable

    allowed, reason = authorize_snapshot_frontend_action(
        "navigate_workspace",
        "nav-12345678",
        {"workspace": "Contacts", "action_id": "nav-12345678"},
        turn_id="turn-1",
    )
    assert (allowed, reason) == (True, "UI_STATE_CONTRACT_MATCHED")

    assert authorize_snapshot_frontend_action(
        "navigate_workspace",
        "nav-12345678",
        {"workspace": "Contacts", "action_id": "nav-other123"},
        turn_id="turn-1",
    ) == (False, "NOT_IDEMPOTENT_UI_STATE_ACTION")
    assert authorize_snapshot_frontend_action(
        "prepare_transfer_draft",
        "act-unreserved",
        {"action_id": "act-unreserved"},
        turn_id="turn-1",
    ) == (False, "NO_MATCHING_PENDING_RESERVATION")


def test_workspace_and_account_frontend_contracts_are_idempotent_ui_state_only():
    registry = json.loads(
        (ROOT / "shared" / "contracts" / "registry.json").read_text(encoding="utf-8")
    )
    capabilities = registry["capabilities"]
    expected = {
        "frontend.workspace.navigate": "navigate_workspace",
        "frontend.account.select": "select_account",
        "frontend.account.clear_selection": "clear_account_selection",
    }
    for capability_id, name in expected.items():
        contract = capabilities[capability_id]
        assert contract["kind"] == "frontend"
        assert contract["name"] == name
        assert contract["authorization"]["agent_invocable"] is True
        assert contract["execution"]["model_invocable"] is True
        assert contract["execution"]["effect"] == "ui_state_only"
        assert contract["execution"]["idempotent"] is True

    transfer = capabilities["frontend.transfer.prepare_draft"]
    assert transfer["execution"]["effect"] == "draft_only"
    assert transfer["execution"]["idempotent"] is False


def test_no_parallel_legacy_contact_transfer_owner_remains_in_runtime_sources():
    search_roots = [ROOT / "services", ROOT / "shared"]
    forbidden = (
        "resolve_contact_transfer_step",
        "_contact_action_call",
        "_PENDING_TRANSFER_KEY",
    )
    hits = []
    for base in search_roots:
        for path in base.rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            for token in forbidden:
                if token in source:
                    hits.append(f"{path.relative_to(ROOT)}:{token}")
    assert hits == [], f"Legacy parallel transfer implementation remains: {hits}"


def test_active_draft_admission_guard_only_blocks_a_new_explicit_transfer():
    source = AGENT_PATH.read_text(encoding="utf-8")
    start = source.index("def _start_explicit_transfer_workflow(")
    end = source.find("\ndef ", start + 5)
    body = source[start : end if end >= 0 else None]
    explicit_request = body.index("workflow = build_explicit_transfer_workflow")
    no_transfer_return = body.index("if not workflow:")
    active_draft_guard = body.index("active_record = get_active_transfer_draft")
    missing_thread_guard = body.index("if not thread_id:")
    assert explicit_request < no_transfer_return < missing_thread_guard < active_draft_guard


def test_call_model_resumes_pending_transfer_before_navigation_and_semantic_interpretation():
    source = AGENT_PATH.read_text(encoding="utf-8")
    start = source.index("    async def call_model(state: ORAIState)")
    end = source.find("\n    async def ", start + 10)
    body = source[start : end if end >= 0 else None]

    explicit_start = body.index("transfer_start = _start_explicit_transfer_workflow")
    transfer_resume = body.index("transfer_step = _handle_transfer_workflow")
    navigation_resume = body.index("navigation_step = _pending_navigation_message")
    assert explicit_start < transfer_resume < navigation_resume
    safe_start = source.index(
        "    async def safe_call_model(state: ORAIState, config: RunnableConfig)"
    )
    safe_end = source.find("\n    async def ", safe_start + 10)
    safe_body = source[safe_start : safe_end if safe_end >= 0 else None]
    assert "state = _with_runtime_thread_id(state, config)" in safe_body
    assert "return await call_model(state)" in safe_body


def test_transfer_replay_blocks_are_customer_messages_not_old_action_receipts():
    tree = _module(AGENT_PATH)
    function = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_transfer_replay_response"
    )
    block_branch = next(
        node
        for node in function.body
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.BoolOp)
        and any(
            isinstance(value, ast.Name) and value.id == "block_new_request"
            for value in node.test.values
        )
    )
    branch_source = ast.get_source_segment(AGENT_PATH.read_text(encoding="utf-8"), block_branch)
    assert "_transfer_blocked_message" in branch_source
    assert "_workflow_message" not in branch_source
    assert "oraiflow_frontend_action_receipt" not in branch_source


def test_runtime_owned_transfer_calls_keep_progress_as_protocol_not_customer_prose():
    tree = _module(AGENT_PATH)
    target_names = {
        "_start_explicit_transfer_workflow",
        "_internal_read_tool_call",
        "_prepare_transfer_draft_action",
    }
    functions = {
        node.name: node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in target_names
    }
    assert set(functions) == target_names

    for name, function in functions.items():
        calls = [
            node
            for node in ast.walk(function)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "AIMessage"
        ]
        assert calls, f"{name} must construct an assistant/tool message"
        for call in calls:
            content = next((kw.value for kw in call.keywords if kw.arg == "content"), None)
            if isinstance(content, ast.Name):
                assignments = [
                    node
                    for node in ast.walk(function)
                    if isinstance(node, ast.Assign)
                    and any(
                        isinstance(target, ast.Name) and target.id == content.id
                        for target in node.targets
                    )
                ]
                text_values = [
                    node.value
                    for assignment in assignments
                    for node in ast.walk(assignment.value)
                    if isinstance(node, ast.Constant) and isinstance(node.value, str)
                ]
            else:
                text_values = (
                    [
                        node.value
                        for node in ast.walk(content)
                        if isinstance(node, ast.Constant) and isinstance(node.value, str)
                    ]
                    if content is not None
                    else []
                )
            # Progress is already shown by the frontend's tool activity UI.
            # Keep these protocol tool-call messages text-empty so the customer
            # receives only the workflow's targeted clarification and terminal ack.
            assert text_values == [""], f"{name} must not duplicate tool progress as chat prose"


def test_transaction_analysis_is_preserved_as_a_pending_semantic_task():
    source = AGENT_PATH.read_text(encoding="utf-8")
    start = source.index("def _pending_semantic_tasks(")
    end = source.find("\ndef ", start + 5)
    body = source[start : end if end >= 0 else None]
    assert '"TRANSACTION_ANALYSIS"' in body
    assert '"semantic_slots"' in body
    assert '"semantic_evidence"' in body


def test_call_model_has_a_fail_closed_draft_requested_fallback_before_interpretation():
    source = AGENT_PATH.read_text(encoding="utf-8")
    start = source.index("    async def call_model(state: ORAIState)")
    end = source.find("\n    async def ", start + 10)
    body = source[start : end if end >= 0 else None]
    barrier = body.index("transfer_draft_hard_barrier_fallback")
    interpretation = body.index("assessment_prompt = build_assessment_prompt")
    assert barrier < interpretation
    assert "pending_transfer_before_resume" in body
    assert "turn_id=turn_context.turn_id" in body[barrier - 1800 : barrier + 800]


def test_graph_route_stops_after_a_successful_frontend_action_acknowledgement():
    tree = _module(AGENT_PATH)
    route = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "route"
    )
    calls = [
        node
        for node in ast.walk(route)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "has_successful_frontend_ack_after_latest_user"
    ]
    assert calls, "Graph re-entry must check the current turn's verified action receipt"
    assert any(
        isinstance(node, ast.Return) and isinstance(node.value, ast.Name) and node.value.id == "END"
        for node in ast.walk(route)
    )


def test_demo_agui_graph_resumes_pending_navigation_before_generic_help_or_chat_fallback():
    source = AGUI_PATH.read_text(encoding="utf-8")
    assert "_pending_navigation_message," in source
    continuation = source.index("navigation_continuation = _pending_navigation_message(state)")
    help_fallback = source.index("workspace_help = workspace_help_for_request", continuation)
    navigation_dispatch = source.index(
        "navigation_step = _workspace_navigation_step", help_fallback
    )
    assert continuation < help_fallback < navigation_dispatch


def test_snapshot_recovery_preserves_registered_copilotkit_presentation_and_frontend_calls():
    source = AGUI_PATH.read_text(encoding="utf-8")
    assert "ToolCallStartEvent" in source
    assert "ToolCallArgsEvent" in source
    assert "ToolCallEndEvent" in source
    assert "ToolCallResultEvent" in source
    lifecycle_source = (ROOT / "services/agent_runtime/frontend_action_lifecycle.py").read_text(
        encoding="utf-8"
    )
    assert "snapshot_tool_call_names=_snapshot_recovery_tool_names()" in source
    assert (
        "snapshot_non_replayable_tool_call_names=_snapshot_non_replayable_tool_call_names()"
        in source
    )
    assert 'registry.get("presentations")' in lifecycle_source
    assert 'contract.get("kind") == "mcp"' in lifecycle_source
    assert 'contract.get("kind") == "frontend"' in lifecycle_source
    assert 'execution.get("effect") == "ui_state_only"' in lifecycle_source


def test_demo_agui_stops_after_verified_frontend_action_acknowledgement():
    source = AGUI_PATH.read_text(encoding="utf-8")
    guard = source.index("if has_successful_frontend_ack_after_latest_user(messages):")
    latest_user = source.index("latest = next((m for m in reversed(messages)", guard)
    assert guard < latest_user
    assert 'return {"messages": []}' in source[guard:latest_user]


def test_demo_agui_wraps_successful_browser_receipts_in_a_durable_action_ack():
    source = AGUI_PATH.read_text(encoding="utf-8")
    assert "_frontend_action_ack_message," in source
    assert '"capability_id": registered[0]' in source
    assert '"tool_call_id": str(message_value(last_message, "tool_call_id", ""))' in source
    assert (
        'if outcome == "SUCCESS" and status in {"draft_opened", "opened", "selected", "cleared"}'
        in source
    )
    assert 'return {"messages": [_frontend_action_ack_message(reply, receipt)]}' in source


def test_demo_agui_reads_serialized_messages_via_shared_message_accessors():
    source = AGUI_PATH.read_text(encoding="utf-8")
    assert "from shared.pending_task import message_type, message_value" in source
    assert 'message_type(last_message) == "tool"' in source
    assert 'message_type(m) == "human"' in source
    assert 'message_value(latest, "content", "")' in source


def test_demo_agui_reaches_browser_receipt_acknowledgement_before_final_replay_guard():
    source = AGUI_PATH.read_text(encoding="utf-8")
    respond_start = source.index("async def _respond(state: ORAIState):")
    guard = source.index(
        "if has_successful_frontend_ack_after_latest_user(messages):", respond_start
    )
    tool_result = source.index(
        'if last_message is not None and message_type(last_message) == "tool":', respond_start
    )
    ack_return = source.index(
        'return {"messages": [_frontend_action_ack_message(reply, receipt)]}', tool_result
    )
    assert guard < tool_result < ack_return
    graph_respond_start = source.index(
        "async def respond(state: ORAIState, config: RunnableConfig):"
    )
    assert "state = _with_runtime_thread_id(state, config)" in source[graph_respond_start:]
    assert "result = await _respond(state)" in source[graph_respond_start:]
    # The replay helper's unit contract deliberately excludes raw ToolMessages;
    # this block therefore runs on a new browser receipt and emits the final ack.


def test_explicit_transfer_replay_uses_stable_request_and_operation_ids():
    source = AGENT_PATH.read_text(encoding="utf-8")
    start = source.index("def _start_explicit_transfer_workflow(")
    end = source.find("\ndef ", start + 5)
    body = source[start : end if end >= 0 else None]
    assert "transfer_workflow_id(messages, thread_id, turn_id=turn_id)" in body
    assert "latest_transfer_workflow_record(" in body
    assert "workflow_id=request_workflow_id" in body
    assert "transfer_draft_replay_status(" in body
    assert "transfer_operation_id(" in body
    assert "transfer_workflow_replay_suppressed" in body


def test_transfer_frontend_action_registration_is_stable_across_lifecycle_updates():
    source = (ROOT / "apps" / "web" / "src" / "main.jsx").read_text(encoding="utf-8")
    marker = "name: 'prepare_transfer_draft'"
    start = source.index(marker)
    next_hook = source.find("\n  const dateLabel", start)
    body = source[start:next_hook]
    assert "transferActionRuntimeRef.current" in body
    assert "}, [])" in body
    assert "}, [accounts, contacts, transferDraftLifecycle])" not in body


def test_transfer_workflow_documentation_matches_conversation_ownership_contract():
    documentation = (ROOT / "docs" / "TRANSFER-WORKFLOW.md").read_text(encoding="utf-8")
    required_contract_statements = (
        "AG-UI `thread_id`",
        "stable Agent Turn ID is the primary idempotency key",
        "one-active-draft admission rule",
        "isolated conversation scope",
        "shared `__default__` conversation",
        "exact workflow ID and action ID",
        "process-local",
        "shared durable idempotency store",
    )
    for statement in required_contract_statements:
        assert statement in documentation, statement
