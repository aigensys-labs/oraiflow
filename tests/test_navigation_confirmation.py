from types import SimpleNamespace

from services.agent_runtime.navigation import (
    PENDING_NAVIGATION_KEY,
    navigation_confirmation_metadata,
    navigation_action_already_emitted,
    navigation_action_id,
    navigation_context_receipt,
    is_incomplete_navigation_request,
    is_explicit_workspace_view_request,
    resolve_workspace_target,
    attach_navigation_task,
    resolve_pending_navigation_confirmation,
    resolve_workspace_request,
)


def _ai(content, pending=None):
    return SimpleNamespace(
        type="ai",
        content=content,
        additional_kwargs={PENDING_NAVIGATION_KEY: pending} if pending else {},
    )


def _human(content):
    return SimpleNamespace(type="human", content=content, additional_kwargs={})


def test_affirmative_confirms_only_the_immediately_pending_workspace_action():
    pending = navigation_confirmation_metadata("Controls & audit")
    messages = [
        _ai("I found Controls & audit. Would you like me to open it?", pending),
        _human("yes"),
    ]
    decision = resolve_pending_navigation_confirmation(messages, "yes", {"navigate_workspace"})
    assert decision is not None
    assert decision["kind"] == "EXECUTE"
    assert decision["workspace"] == "Controls & audit"
    assert decision["action_name"] == "navigate_workspace"


def test_ok_and_okay_confirm_only_an_immediately_pending_workspace_action():
    for answer in ("ok", "okay", "OK.", "alright", "sure please"):
        pending = navigation_confirmation_metadata("Contacts")
        messages = [
            _ai("I found Contacts. Would you like me to open that workspace?", pending),
            _human(answer),
        ]
        decision = resolve_pending_navigation_confirmation(messages, answer, {"navigate_workspace"})
        assert decision is not None
        assert decision["kind"] == "EXECUTE"
        assert decision["workspace"] == "Contacts"


def test_negative_confirmation_cancels_navigation():
    pending = navigation_confirmation_metadata("Controls & audit")
    messages = [_ai("Would you like me to open Controls & audit?", pending), _human("no")]
    decision = resolve_pending_navigation_confirmation(messages, "no", {"navigate_workspace"})
    assert decision == {
        "kind": "CANCELLED",
        "workspace": "Controls & audit",
        "action_id": pending["action_id"],
        "navigation_epoch": pending["navigation_epoch"],
    }


def test_yes_without_pending_navigation_does_not_navigate():
    messages = [_ai("What would you like to do next?"), _human("yes")]
    assert resolve_pending_navigation_confirmation(messages, "yes", {"navigate_workspace"}) is None


def test_unrelated_turn_does_not_confirm_navigation_or_leave_stale_pending_proposal():
    pending = navigation_confirmation_metadata("Controls & audit")
    messages = [
        _ai("Would you like me to open Controls & audit?", pending),
        _human("What's my balance?"),
        _ai("I can retrieve your account balances."),
        _human("yes"),
    ]
    assert resolve_pending_navigation_confirmation(messages, "yes", {"navigate_workspace"}) is None


def test_navigation_requires_registered_action_available_in_current_view():
    pending = navigation_confirmation_metadata("Controls & audit")
    messages = [_ai("Would you like me to open it?", pending), _human("yes")]
    decision = resolve_pending_navigation_confirmation(messages, "yes", set())
    assert decision is not None
    assert decision["kind"] == "UNAVAILABLE"


def test_navigation_rejects_unallowlisted_workspace_in_stored_state():
    pending = {**navigation_confirmation_metadata("/admin"), "status": "AWAITING_CONFIRMATION"}
    messages = [_ai("Would you like me to open it?", pending), _human("yes")]
    decision = resolve_pending_navigation_confirmation(messages, "yes", {"navigate_workspace"})
    assert decision is not None
    assert decision["kind"] == "UNAVAILABLE"


def test_resource_show_and_list_requests_resolve_to_the_registered_workspace():
    cases = {
        "show me my contacts": "Contacts",
        "Show my contacts.": "Contacts",
        "what are my contacts?": "Contacts",
        "what contacts do I have?": "Contacts",
        "who are my saved contacts?": "Contacts",
        "list my contacts": "Contacts",
        "show me contacts": "Contacts",
        "list saved beneficiaries": "Contacts",
        "take me to contacts": "Contacts",
        "show me audit": "Controls & audit",
        "take me to audit": "Controls & audit",
        "show policy monitor": "Policy monitor",
        "take me to policy monitoring": "Policy monitor",
        "open decision monitoring": "Policy monitor",
        "show my recent transactions": "Activity",
        "show me my accounts": "Accounts",
    }
    for utterance, expected in cases.items():
        assert resolve_workspace_request(utterance) == expected, utterance


def test_direct_resource_view_verbs_are_explicit_without_a_confirmation_turn():
    for utterance in (
        "Show my contacts",
        "List my saved beneficiaries",
        "Show me my accounts",
        "Show my recent transactions",
    ):
        assert is_explicit_workspace_view_request(utterance) is True, utterance
    for utterance in (
        "what is my balance?",
        "where are my contacts?",
        "what is the Contacts workspace for?",
    ):
        assert is_explicit_workspace_view_request(utterance) is False, utterance


def test_information_and_concept_questions_are_not_misrouted_to_workspace_pages():
    for utterance in (
        "what is my balance?",
        "what are saved beneficiaries?",
        "where is audit?",
        "what's my total sum?",
    ):
        assert resolve_workspace_request(utterance) is None, utterance


def _tool_call(workspace, action_id="nav-1234567890abcdef"):
    return SimpleNamespace(
        type="ai",
        content="",
        additional_kwargs={},
        tool_calls=[
            {
                "name": "navigate_workspace",
                "args": {"workspace": workspace, "action_id": action_id},
                "id": action_id,
            }
        ],
    )


def test_navigation_dispatch_is_one_shot_within_the_same_customer_turn():
    messages = [_human("show me my contacts"), _tool_call("Contacts")]
    assert navigation_action_already_emitted(messages, "Contacts") is True


def test_navigation_receipt_consumes_the_action_for_the_current_turn():
    tool = SimpleNamespace(type="tool", name="navigate_workspace", content='{"outcome":"SUCCESS"}')
    messages = [_human("show me my contacts"), _tool_call("Contacts"), tool]
    assert navigation_action_already_emitted(messages, "Contacts") is True


def test_navigation_acknowledgement_consumes_the_action_for_the_current_turn():
    ack = SimpleNamespace(
        type="ai",
        content="I've opened Contacts for you.",
        tool_calls=[],
        additional_kwargs={
            "oraiflow_frontend_action_receipt": {
                "capability_id": "frontend.workspace.navigate",
                "status": "opened",
            }
        },
    )
    messages = [_human("show me my contacts"), _tool_call("Contacts"), ack]
    assert navigation_action_already_emitted(messages, "Contacts") is True


def test_manual_later_request_can_navigate_to_the_same_workspace_again():
    messages = [
        _human("show me my contacts"),
        _tool_call("Contacts"),
        _human("show me my accounts"),
    ]
    assert navigation_action_already_emitted(messages, "Accounts") is False
    assert navigation_action_already_emitted(messages, "Contacts") is False


def test_navigation_action_from_an_earlier_turn_does_not_block_a_new_turn():
    messages = [
        _human("show me my contacts"),
        _tool_call("Contacts"),
        _human("take me to contacts"),
    ]
    assert navigation_action_already_emitted(messages, "Contacts") is False


def test_navigation_action_id_is_stable_when_same_turn_is_replayed_after_context_refresh():
    messages = [_human("show me my contacts")]
    first = navigation_action_id(messages, "Contacts", "thread-abc")
    replay = navigation_action_id(messages, "Contacts", "thread-abc")
    assert first == replay
    assert first.startswith("nav-")


def test_new_customer_turn_gets_a_new_navigation_action_id_even_for_same_destination():
    first_turn = [_human("show me my contacts")]
    second_turn = [_human("show me my contacts"), _human("show me my contacts")]
    first = navigation_action_id(first_turn, "Contacts", "thread-abc")
    second = navigation_action_id(second_turn, "Contacts", "thread-abc")
    assert first != second


def test_lets_go_to_registered_workspace_is_a_canonical_navigation_request():
    assert resolve_workspace_request("let's go to Contacts") == "Contacts"
    assert resolve_workspace_request("let's go to audit") == "Controls & audit"


def test_incomplete_navigation_request_is_preserved_as_a_typed_task():
    from shared.pending_task import latest_pending_task

    assistant = _ai("Which ORAIflow workspace would you like me to open?")
    attach_navigation_task(
        assistant, "AWAITING_DESTINATION", {"destination_query": "take me there"}
    )
    messages = [assistant, _human("Contacts")]
    pending = latest_pending_task(messages, domain="navigation")
    assert pending is not None
    assert pending.stage == "AWAITING_DESTINATION"
    assert resolve_workspace_target("Contacts") == "Contacts"


def test_navigation_verbs_without_destination_are_recognized_without_phrase_catalogue_growth():
    for utterance in ("let's go", "go to", "take me there", "open", "navigate to"):
        assert is_incomplete_navigation_request(utterance), utterance
    assert not is_incomplete_navigation_request("what is the Contacts workspace?")


def test_take_me_to_academy_then_resolves_registered_destination():
    assert resolve_workspace_request("take me to academy then") == "Academy"
    assert resolve_workspace_target("academy") == "Academy"


def test_navigation_destination_reply_does_not_treat_discourse_marker_as_workspace_name():
    assert resolve_workspace_target("Academy then") == "Academy"


def test_current_workspace_context_completes_the_exact_pending_navigation_action():
    messages = [_human("academy")]
    action_id = "nav-1234567890abcdef"
    messages.append(
        SimpleNamespace(
            type="ai",
            content="",
            additional_kwargs={},
            tool_calls=[
                {
                    "name": "navigate_workspace",
                    "args": {
                        "workspace": "Academy",
                        "action_id": action_id,
                        "navigation_epoch": 2,
                    },
                    "id": action_id,
                }
            ],
        )
    )
    receipt = navigation_context_receipt(messages, "Academy")
    assert receipt == {
        "capability_id": "frontend.workspace.navigate",
        "tool_call_id": action_id,
        "action_id": action_id,
        "status": "opened",
        "workspace": "Academy",
        "source": "validated_application_context",
    }


def test_navigation_context_does_not_acknowledge_a_different_workspace_or_turn():
    action_id = "nav-1234567890abcdef"
    action = SimpleNamespace(
        type="ai",
        content="",
        additional_kwargs={},
        tool_calls=[
            {
                "name": "navigate_workspace",
                "args": {
                    "workspace": "Academy",
                    "action_id": action_id,
                },
                "id": action_id,
            }
        ],
    )
    assert navigation_context_receipt([_human("academy"), action], "Contacts") is None
    assert (
        navigation_context_receipt([_human("academy"), action, _human("open contacts")], "Academy")
        is None
    )


def test_navigation_context_does_not_override_an_explicit_tool_result():
    action_id = "nav-1234567890abcdef"
    action = SimpleNamespace(
        type="ai",
        content="",
        additional_kwargs={},
        tool_calls=[
            {
                "name": "navigate_workspace",
                "args": {
                    "workspace": "Academy",
                    "action_id": action_id,
                },
                "id": action_id,
            }
        ],
    )
    result = SimpleNamespace(
        type="tool",
        name="navigate_workspace",
        tool_call_id=action_id,
        content='{"outcome":"REJECTED"}',
    )
    assert navigation_context_receipt([_human("academy"), action, result], "Academy") is None


def test_navigation_context_receipt_is_terminal_for_the_current_agent_turn():
    from services.agent_runtime.action_response_guard import (
        has_successful_frontend_ack_after_latest_user,
    )

    action_id = "nav-1234567890abcdef"
    action = SimpleNamespace(
        type="ai",
        content="",
        additional_kwargs={},
        tool_calls=[
            {
                "name": "navigate_workspace",
                "args": {
                    "workspace": "Academy",
                    "action_id": action_id,
                },
                "id": action_id,
            }
        ],
    )
    receipt = navigation_context_receipt([_human("academy"), action], "Academy")
    assert receipt is not None
    acknowledgement = SimpleNamespace(
        type="ai",
        content="I've opened the Academy workspace for you.",
        tool_calls=[],
        additional_kwargs={"oraiflow_frontend_action_receipt": receipt},
    )
    assert has_successful_frontend_ack_after_latest_user(
        [_human("academy"), action, acknowledgement]
    )


def test_navigation_context_receipt_accepts_the_serialized_agui_message_shape():
    messages = [
        {"role": "user", "content": "academy"},
        {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": "nav-serialized-1234567890",
                    "name": "navigate_workspace",
                    "args": {"workspace": "Academy", "action_id": "nav-serialized-1234567890"},
                }
            ],
        },
    ]
    receipt = navigation_context_receipt(messages, "Academy")
    assert receipt is not None
    assert receipt["action_id"] == "nav-serialized-1234567890"
    assert receipt["workspace"] == "Academy"


def test_navigation_destination_is_recovered_when_agui_drops_custom_pending_metadata():
    from services.agent_runtime.navigation import recover_navigation_destination_from_transcript

    messages = [
        _human("take me there"),
        _ai(
            "Which ORAIflow workspace would you like me to open? Available workspaces: Overview, Academy, Knowledge."
        ),
        _human("academy"),
    ]
    assert recover_navigation_destination_from_transcript(messages, "academy") == "Academy"


def test_navigation_destination_recovery_requires_an_immediately_pending_clarification():
    from services.agent_runtime.navigation import recover_navigation_destination_from_transcript

    cases = [
        [_human("take me there"), _ai("I can help with that."), _human("academy")],
        [
            _human("what is academy?"),
            _ai("Which ORAIflow workspace would you like me to open?"),
            _human("academy"),
        ],
        [
            _human("take me there"),
            _ai("Which ORAIflow workspace would you like me to open?"),
            _human("what is my balance?"),
        ],
    ]
    for messages in cases:
        assert (
            recover_navigation_destination_from_transcript(messages, messages[-1].content) is None
        )


def test_navigation_clarification_current_workspace_is_a_terminal_context_receipt():
    from services.agent_runtime.navigation import navigation_clarification_context_receipt

    messages = [
        _human("take me there"),
        _ai(
            "Which ORAIflow workspace would you like me to open? Available workspaces: Overview, Academy, Knowledge."
        ),
        _human("academy"),
    ]
    receipt = navigation_clarification_context_receipt(messages, "Academy", "thread-abc")
    assert receipt is not None
    assert receipt["capability_id"] == "frontend.workspace.navigate"
    assert receipt["workspace"] == "Academy"
    assert receipt["source"] == "validated_workspace_after_clarification"
    assert receipt["tool_call_id"] == receipt["action_id"]
    assert navigation_clarification_context_receipt(messages, "Overview", "thread-abc") is None


def test_navigation_action_identity_and_replay_detection_support_serialized_agui_messages():
    messages = [
        {"role": "user", "id": "user-academy", "content": "academy"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "name": "navigate_workspace",
                    "args": {
                        "workspace": "Academy",
                        "action_id": "nav-serialized-test",
                        "navigation_epoch": 2,
                    },
                    "id": "nav-serialized-test",
                    "type": "tool_call",
                }
            ],
        },
    ]
    native_messages = [
        SimpleNamespace(type="human", id="user-academy", content="academy"),
        SimpleNamespace(
            type="ai",
            content="",
            tool_calls=[
                {
                    "name": "navigate_workspace",
                    "args": {
                        "workspace": "Academy",
                        "action_id": "nav-serialized-test",
                        "navigation_epoch": 2,
                    },
                    "id": "nav-serialized-test",
                    "type": "tool_call",
                }
            ],
            additional_kwargs={},
        ),
    ]
    assert navigation_action_id(messages[:1], "Academy", "thread-1") == navigation_action_id(
        native_messages[:1],
        "Academy",
        "thread-1",
    )
    assert navigation_action_already_emitted(messages, "Academy")


def test_navigation_context_receipt_can_be_recovered_from_serialized_tool_call():
    messages = [
        {"role": "user", "id": "user-academy", "content": "academy"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "name": "navigate_workspace",
                    "args": {
                        "workspace": "Academy",
                        "action_id": "nav-serialized-receipt",
                        "navigation_epoch": 2,
                    },
                    "id": "nav-serialized-receipt",
                    "type": "tool_call",
                }
            ],
        },
    ]
    receipt = navigation_context_receipt(messages, "Academy")
    assert receipt is not None
    assert receipt["action_id"] == "nav-serialized-receipt"
    assert receipt["tool_call_id"] == "nav-serialized-receipt"
