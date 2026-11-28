"""Policy-driven resolution of a customer turn against active conversation context.

This module coordinates deterministic strategies and the existing structured
interpretation call. It does not interpret language with an LLM, select
capabilities, or authorize execution. Domain adapters supply bounded strategies;
uncertain results are deliberately returned to the normal interpreter.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from shared.contracts.decision_routing import (
    load_decision_routing_policy,
)

ResolutionAction = Literal[
    "ACCEPT_CONTEXT",
    "DECLINE_CONTEXT",
    "CONTINUE_CONTEXT",
    "MODIFY_CONTEXT",
    "ANSWER_CLARIFICATION",
    "NEW_REQUEST",
    "CHANGE_TOPIC",
    "ASK_CLARIFICATION",
    "SELECT_CANDIDATE",
]

_CONTEXT_REQUIRED_ACTIONS = {
    "ACCEPT_CONTEXT",
    "DECLINE_CONTEXT",
    "CONTINUE_CONTEXT",
    "MODIFY_CONTEXT",
    "ANSWER_CLARIFICATION",
    "SELECT_CANDIDATE",
}
_CONTEXT_OPTIONAL_ACTIONS = {"ASK_CLARIFICATION"}


class ConversationContextCandidate(BaseModel):
    """One active, typed conversation item eligible for contextual resolution."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    context_id: str = Field(min_length=1, max_length=160)
    profile_id: str = Field(min_length=1, max_length=80)
    context_type: Literal["assistant_offer", "pending_task", "selection", "active_topic"]
    owner_message_id: str = Field(min_length=1, max_length=160)
    status: Literal["ACTIVE"] = "ACTIVE"
    payload: dict[str, Any] = Field(default_factory=dict)


class ConversationResolutionDecision(BaseModel):
    """Semantic relationship between the current message and prior context.

    The decision is advisory. Runtime validation checks that references are
    current and permitted before any context is continued or consumed.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    action: ResolutionAction
    context_id: str | None = Field(default=None, max_length=160)
    requested_aspect: str | None = Field(default=None, max_length=240)
    selected_candidate_id: str | None = Field(default=None, max_length=160)
    confidence: float | None = Field(default=None, ge=0, le=1)
    evidence: str | None = Field(default=None, max_length=240)


class ContextResolutionResult(BaseModel):
    """Outcome of the deterministic-first resolution stage."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    status: Literal["NO_CONTEXT", "DETERMINISTIC", "NEEDS_INTERPRETATION"]
    decision: ConversationResolutionDecision | None = None
    candidates: tuple[ConversationContextCandidate, ...] = ()
    profile_id: str | None = None
    strategy_id: str | None = None


DeterministicStrategy = Callable[
    [str, ConversationContextCandidate], ConversationResolutionDecision | None
]


def _normalise_reply(value: str) -> str:
    """Normalize punctuation and whitespace without changing lexical meaning."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w']+", " ", str(value or "").casefold())).strip()


def binary_confirmation_strategy(
    message: str,
    candidate: ConversationContextCandidate,
) -> ConversationResolutionDecision | None:
    """Resolve only an unambiguous, standalone yes/no against one active context."""
    del candidate  # The candidate is required by the strategy contract, not phrase matching.
    value = _normalise_reply(message)
    affirmative = {
        "yes",
        "yes please",
        "yeah",
        "yeah please",
        "yep",
        "yep please",
        "ok",
        "okay",
        "alright",
        "sure",
        "sure please",
        "certainly",
        "absolutely",
        "yes please",
        "yeah please",
        "yep please",
        "please do",
        "please",
        "do it",
        "go ahead",
        "sounds good",
        "that would help",
        "walk me through it",
        "explain that",
    }
    negative = {
        "no",
        "no thanks",
        "not now",
        "maybe later",
        "cancel",
        "leave it",
        "no please",
        "rather not",
    }
    if value in affirmative:
        return ConversationResolutionDecision(
            action="ACCEPT_CONTEXT",
            confidence=1.0,
            evidence=str(message).strip()[:240],
        )
    if value in negative:
        return ConversationResolutionDecision(
            action="DECLINE_CONTEXT",
            confidence=1.0,
            evidence=str(message).strip()[:240],
        )
    return None


def exact_registered_selection_strategy(
    message: str,
    candidate: ConversationContextCandidate,
) -> ConversationResolutionDecision | None:
    """Resolve an exact label/alias from the bounded choices owned by a context."""
    value = _normalise_reply(message)
    if not value:
        return None
    choices = candidate.payload.get("choices")
    if choices is None:
        choices = candidate.payload.get("workspace_options")
    if not isinstance(choices, (list, tuple)):
        return None
    matched_ids: list[str] = []
    for choice in choices:
        if isinstance(choice, str):
            candidate_id = label = choice
            aliases: list[str] = []
        elif isinstance(choice, dict):
            candidate_id = str(choice.get("candidate_id") or choice.get("id") or "")
            label = str(choice.get("label") or choice.get("name") or "")
            aliases = [str(item) for item in choice.get("aliases", []) if isinstance(item, str)]
        else:
            continue
        if candidate_id and any(
            _normalise_reply(option) == value for option in [label, *aliases] if option.strip()
        ):
            matched_ids.append(candidate_id)
    if len(matched_ids) != 1:
        return None
    return ConversationResolutionDecision(
        action="SELECT_CANDIDATE",
        selected_candidate_id=matched_ids[0],
        confidence=1.0,
        evidence=str(message).strip()[:240],
    )


def _coerce_candidates(
    candidates: list[ConversationContextCandidate | dict[str, Any]] | tuple[Any, ...],
) -> tuple[ConversationContextCandidate, ...]:
    parsed: list[ConversationContextCandidate] = []
    for item in candidates or ():
        try:
            candidate = (
                item
                if isinstance(item, ConversationContextCandidate)
                else ConversationContextCandidate.model_validate(item)
            )
        except (ValidationError, TypeError, ValueError):
            continue
        if candidate.status == "ACTIVE":
            parsed.append(candidate)
    # Stable deduplication: the latest supplied representation wins.
    by_id = {item.context_id: item for item in parsed}
    return tuple(by_id.values())


def resolve_conversation_context(
    message: str,
    candidates: list[ConversationContextCandidate | dict[str, Any]] | tuple[Any, ...],
    *,
    profile_id: str | None = None,
    strategies: dict[str, DeterministicStrategy] | None = None,
) -> ContextResolutionResult:
    """Try configured deterministic strategies; otherwise defer to the LLM.

    An uncertain, modified, compound or competing reply is never rejected here.
    It is returned as NEEDS_INTERPRETATION for the already-scheduled structured
    assessment call. This function never starts a model call itself.
    """
    active = _coerce_candidates(candidates)
    if not active:
        return ContextResolutionResult(status="NO_CONTEXT")

    policy = load_decision_routing_policy().conversation_resolution
    matching_profiles = [
        item
        for item in policy.profiles
        if (profile_id is None or item.profile_id == profile_id)
        and any(candidate.profile_id == item.profile_id for candidate in active)
    ]
    if not matching_profiles:
        return ContextResolutionResult(status="NEEDS_INTERPRETATION", candidates=active)

    # Multiple active profiles/candidates are inherently ambiguous. Give the
    # existing interpreter the context rather than selecting the newest item.
    if len(matching_profiles) != 1:
        return ContextResolutionResult(status="NEEDS_INTERPRETATION", candidates=active)

    profile = matching_profiles[0]
    eligible = tuple(
        item
        for item in active
        if item.profile_id == profile.profile_id and item.context_type in profile.context_types
    )
    if not eligible:
        return ContextResolutionResult(
            status="NEEDS_INTERPRETATION", candidates=active, profile_id=profile.profile_id
        )
    if len(eligible) != 1:
        return ContextResolutionResult(
            status="NEEDS_INTERPRETATION", candidates=eligible, profile_id=profile.profile_id
        )

    registry = {
        "binary_confirmation": binary_confirmation_strategy,
        "exact_registered_selection": exact_registered_selection_strategy,
    }
    registry.update(strategies or {})
    candidate = eligible[0]
    for strategy_id in profile.deterministic_strategies:
        strategy = registry.get(strategy_id)
        if strategy is None:
            continue
        decision = strategy(str(message or ""), candidate)
        if decision is None:
            continue
        if decision.action not in profile.allowed_deterministic_actions:
            continue
        if (
            decision.confidence is None
            or decision.confidence < policy.deterministic_confidence_threshold
        ):
            continue
        validated = decision.model_copy(update={"context_id": candidate.context_id})
        return ContextResolutionResult(
            status="DETERMINISTIC",
            decision=validated,
            candidates=(candidate,),
            profile_id=profile.profile_id,
            strategy_id=strategy_id,
        )

    return ContextResolutionResult(
        status="NEEDS_INTERPRETATION",
        candidates=eligible,
        profile_id=profile.profile_id,
    )


def validate_interpreted_resolution(
    decision: ConversationResolutionDecision | dict[str, Any] | None,
    candidates: list[ConversationContextCandidate | dict[str, Any]] | tuple[Any, ...],
) -> tuple[ConversationResolutionDecision | None, str | None]:
    """Validate an LLM resolution against current active context and profile policy."""
    if decision is None:
        return None, None
    try:
        parsed = (
            decision
            if isinstance(decision, ConversationResolutionDecision)
            else ConversationResolutionDecision.model_validate(decision)
        )
    except (ValidationError, TypeError, ValueError):
        return None, "INVALID_DIALOGUE_RESOLUTION_SCHEMA"

    active = _coerce_candidates(candidates)
    if parsed.action in _CONTEXT_REQUIRED_ACTIONS:
        target = next((item for item in active if item.context_id == parsed.context_id), None)
        if target is None:
            return None, "DIALOGUE_CONTEXT_REFERENCE_NOT_ACTIVE"
        profile = next(
            (
                item
                for item in load_decision_routing_policy().conversation_resolution.profiles
                if item.profile_id == target.profile_id
            ),
            None,
        )
        if profile is None or parsed.action not in profile.allowed_llm_actions:
            return None, "DIALOGUE_ACTION_NOT_ALLOWED_BY_PROFILE"
        if parsed.action == "SELECT_CANDIDATE":
            choices = target.payload.get("choices")
            if choices is None:
                choices = target.payload.get("workspace_options")
            valid_ids = set()
            for choice in choices if isinstance(choices, (list, tuple)) else []:
                if isinstance(choice, str):
                    valid_ids.add(choice)
                elif isinstance(choice, dict):
                    value = choice.get("candidate_id") or choice.get("id")
                    if value is not None:
                        valid_ids.add(str(value))
            if not parsed.selected_candidate_id or parsed.selected_candidate_id not in valid_ids:
                return None, "DIALOGUE_CANDIDATE_NOT_AVAILABLE"
    elif parsed.action in _CONTEXT_OPTIONAL_ACTIONS and parsed.context_id:
        target = next((item for item in active if item.context_id == parsed.context_id), None)
        if target is None:
            return None, "DIALOGUE_CONTEXT_REFERENCE_NOT_ACTIVE"
        profile = next(
            (
                item
                for item in load_decision_routing_policy().conversation_resolution.profiles
                if item.profile_id == target.profile_id
            ),
            None,
        )
        if profile is None or parsed.action not in profile.allowed_llm_actions:
            return None, "DIALOGUE_ACTION_NOT_ALLOWED_BY_PROFILE"
    elif parsed.context_id:
        return None, "UNEXPECTED_DIALOGUE_CONTEXT_REFERENCE"
    return parsed, None


def context_candidate_payload(
    result: ContextResolutionResult,
) -> list[dict[str, Any]]:
    """Serialize active contexts and their profile-specific outcomes for the interpreter."""
    profiles = {
        item.profile_id: item
        for item in load_decision_routing_policy().conversation_resolution.profiles
    }
    payload = []
    for item in result.candidates:
        profile = profiles.get(item.profile_id)
        allowed_fields = set(profile.model_context_fields) if profile else set()
        # Only the profile's explicitly declared semantic context is exposed to
        # the model. Runtime-only workflow/action IDs, tool names, capability IDs
        # and execution arguments remain on the server side.
        model_context = {key: value for key, value in item.payload.items() if key in allowed_fields}
        payload.append(
            {
                "context_id": item.context_id,
                "profile_id": item.profile_id,
                "context_type": item.context_type,
                "status": item.status,
                "payload": model_context,
                "allowed_llm_actions": list(profile.allowed_llm_actions) if profile else [],
            }
        )
    return payload
