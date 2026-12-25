"""Model a system as attack steps and find which controls break every path to a goal.

A step needs some capabilities and grants others. Each step may list controls that stop it.
Used by security/00 and security/09. Standard library only.
"""

from dataclasses import dataclass
from itertools import combinations


@dataclass(frozen=True)
class Step:
    name: str
    needs: frozenset[str]
    gives: str
    stopped_by: frozenset[str] = frozenset()


def step(name: str, needs: str, gives: str, stopped_by: str = "") -> Step:
    return Step(name, frozenset(needs.split()), gives, frozenset(stopped_by.split()))


def reachable(steps: list[Step], start: set[str], controls: set[str] = frozenset()) -> dict[str, Step | None]:
    """Capabilities the attacker ends up with, each mapped to the step that granted it."""
    have: dict[str, Step | None] = {c: None for c in start}
    changed = True
    while changed:
        changed = False
        for s in steps:
            if s.gives not in have and s.needs <= have.keys() and not (s.stopped_by & set(controls)):
                have[s.gives] = s
                changed = True
    return have


def explain(have: dict[str, Step | None], goal: str) -> list[str]:
    """Names of the steps leading to goal, in an order that satisfies every precondition."""
    order: list[str] = []

    def visit(cap: str) -> None:
        s = have[cap]
        if s is None or s.name in order:
            return
        for need in sorted(s.needs):
            visit(need)
        order.append(s.name)

    visit(goal)
    return order


def minimal_cuts(steps: list[Step], start: set[str], goal: str, max_size: int = 3) -> list[set[str]]:
    """Smallest control sets that make the goal unreachable (brute force; fine for a whiteboard model)."""
    controls = sorted(set().union(*(s.stopped_by for s in steps)))
    for size in range(max_size + 1):
        cuts = [set(c) for c in combinations(controls, size) if goal not in reachable(steps, start, set(c))]
        if cuts:
            return cuts
    return []


# The worked example from chapter 00: a SaaS with a link-preview feature and a public repo.
EXAMPLE = [
    step("SSRF in link preview", "internet", "internal_http", "egress_proxy"),
    step("Read instance metadata", "internal_http", "node_role", "egress_proxy imdsv2_hop1"),
    step("Node role lists buckets", "node_role", "customer_data", "least_privilege_role"),
    step("Fork PR runs in trusted CI", "internet", "ci_code_exec", "no_untrusted_ci"),
    step("Read long-lived cloud key", "ci_code_exec", "deploy_key", "oidc_federation"),
    step("Deploy key reads buckets", "deploy_key", "customer_data", "least_privilege_role"),
]

if __name__ == "__main__":
    have = reachable(EXAMPLE, {"internet"})
    print("path:", " -> ".join(explain(have, "customer_data")))
    after = reachable(EXAMPLE, {"internet"}, {"egress_proxy"})
    print("after egress_proxy:", " -> ".join(explain(after, "customer_data")))
    for cut in minimal_cuts(EXAMPLE, {"internet"}, "customer_data"):
        print("minimal cut:", sorted(cut))
