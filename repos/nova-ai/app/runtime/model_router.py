"""Lightweight scenario-based model routing for the Agent runtime.

Design goal: zero new dependencies and no DB migrations. The resolver reads
the existing ``ProjectAIConfig.default_chat_model`` plus an optional scenario
map from the agent config. Callers pass a scenario name (agent / qa / summary);
the resolver picks the configured model, and falls back to the project default.

Scenario map format (in agent.config JSON)::

    {
      "model_routes": {
        "agent": "gpt-4o",
        "qa": "deepseek-chat"
      }
    }
"""

from __future__ import annotations

from typing import Any, Dict, Optional


DEFAULT_SCENARIO = "agent"


def resolve_model_name(
    agent_config: Optional[Dict[str, Any]],
    project_config: Any = None,
    scenario: str = DEFAULT_SCENARIO,
    explicit_model: Optional[str] = None,
) -> Optional[str]:
    """
    Resolve the model to use, in priority order:

    1. model explicitly set on the agent (highest priority, unchanged behaviour)
    2. ``agent_config["model_routes"][scenario]``
    3. project's default chat model
    4. None (let the LLM layer use its own default)
    """
    if explicit_model:
        return explicit_model

    routes = (agent_config or {}).get("model_routes") or {}
    if isinstance(routes, dict):
        routed = routes.get(scenario)
        if routed:
            return str(routed)

    if project_config and project_config.default_chat_model:
        return project_config.default_chat_model

    return None
