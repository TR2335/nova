# 2026-12-17
"""
Enhanced ACL filtering with role inheritance, wildcard patterns, deny-precedence
and decision auditing. Pure logic, no database.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from fnmatch import fnmatch
from typing import Dict, Iterable, List, Optional, Set


@dataclass
class ACLRule:
    principal: str
    resource: str = "*"
    allow: bool = True
    inherited: bool = False


@dataclass
class Decision:
    chunk_id: str
    principal: str
    allowed: bool
    reason: str
    matched_rule: Optional[str] = None
    at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class RoleResolver:
    """Expand a user into its roles (transitively)."""

    def __init__(self, role_graph: Optional[Dict[str, Iterable[str]]] = None) -> None:
        self.graph = {k: set(v) for k, v in (role_graph or {}).items()}

    def expand(self, principal: str) -> Set[str]:
        seen: Set[str] = set()
        stack = [principal]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(self.graph.get(cur, ()))
        return seen


class ACLRuleSet:
    """Evaluate allow/deny rules with deny taking precedence."""

    def __init__(
        self,
        rules: Optional[Iterable[ACLRule]] = None,
        role_resolver: Optional[RoleResolver] = None,
        default_allow: bool = False,
    ) -> None:
        self.rules = list(rules or [])
        self.resolver = role_resolver or RoleResolver()
        self.default_allow = default_allow

    def evaluate(self, principal: str, resource: str) -> Decision:
        identities = self.resolver.expand(principal)
        deny: Optional[ACLRule] = None
        allow: Optional[ACLRule] = None

        for rule in self.rules:
            if rule.principal not in identities:
                continue
            if not fnmatch(resource, rule.resource):
                continue
            if rule.allow:
                allow = allow or rule
            else:
                deny = deny or rule

        if deny:
            return Decision(
                chunk_id=resource, principal=principal, allowed=False,
                reason="deny rule matched", matched_rule=deny.principal,
            )
        if allow:
            return Decision(
                chunk_id=resource, principal=principal, allowed=True,
                reason="allow rule matched", matched_rule=allow.principal,
            )
        return Decision(
            chunk_id=resource, principal=principal,
            allowed=self.default_allow,
            reason="default decision",
        )


class ACLFilter:
    """Filter candidate chunks with auditing and decision cache."""

    def __init__(self, ruleset: ACLRuleSet) -> None:
        self.ruleset = ruleset
        self._cache: Dict[tuple[str, str], bool] = {}
        self.audit_log: List[Decision] = []

    def is_allowed(self, principal: str, resource: str) -> bool:
        key = (principal, resource)
        if key in self._cache:
            return self._cache[key]
        decision = self.ruleset.evaluate(principal, resource)
        self._cache[key] = decision.allowed
        self.audit_log.append(decision)
        return decision.allowed

    def filter(
        self,
        principal: str,
        candidates: Iterable[tuple[str, float]],
    ) -> List[tuple[str, float]]:
        return [
            (cid, score) for cid, score in candidates
            if self.is_allowed(principal, cid)
        ]

    def decision_for(self, principal: str, resource: str) -> Optional[Decision]:
        for d in reversed(self.audit_log):
            if d.principal == principal and d.chunk_id == resource:
                return d
        return None

    def clear_cache(self) -> None:
        self._cache.clear()

    def stats(self) -> Dict[str, int]:
        allowed = sum(1 for d in self.audit_log if d.allowed)
        return {
            "decisions": len(self.audit_log),
            "allowed": allowed,
            "denied": len(self.audit_log) - allowed,
            "cache_entries": len(self._cache),
        }
