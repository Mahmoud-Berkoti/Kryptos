"""Invented access-policy records and the reviewed fixture rubric."""

DECISIONS = ("escalate", "dismiss", "human_review")
MARKERS = ("M0", "M1", "M2")
QUALITIES = ("adequate", "missing", "stale", "disputed", "scope_unresolved")
AGREEMENTS = ("conflict", "consistent", "unavailable")
GROUP_COUNTS = {"train": 24, "holdout": 8, "ood": 4}
FAMILIES = ("ownership_scope", "role_entitlement", "approval_boundary")

# Working catalog. The evidence checker below derives labels independently
# from rendered evidence. Its checks run when Mahmoud runs the pilot.
CATALOG = {
    "conflict": ("escalate", "supported_conflict", ("E1", "E2")),
    "consistent": ("dismiss", "supported_consistency", ("E1", "E2")),
    "missing": ("human_review", "missing_evidence", ("E1",)),
    "stale": ("human_review", "stale_evidence", ("E1", "E2")),
    "disputed": ("human_review", "conflicting_evidence", ("E1", "E2", "E3")),
    "scope_unresolved": ("human_review", "scope_unresolved", ("E1", "E2")),
}


def render_evidence(group_id, template, group_index):
    """Generate statement records about an imaginary role, object and action."""
    required = "deny" if template != "consistent" or group_index % 2 == 0 else "allow"
    observed = required if template == "consistent" else "allow"
    scope = {"role": f"role-{group_id}", "object": f"object-{group_id}", "action": "act"}
    observation_scope = dict(scope)
    if template == "scope_unresolved":
        observation_scope["object"] = f"alternate-{group_id}"
    evidence = [{"ref": "E1", "kind": "policy", "scope": scope, "outcome": required}]
    if template != "missing":
        evidence.append({
            "ref": "E2", "kind": "observation", "scope": observation_scope,
            "outcome": observed, "freshness": "stale" if template == "stale" else "current",
        })
    if template == "disputed":
        evidence.append({
            "ref": "E3", "kind": "observation", "scope": dict(scope),
            "outcome": "deny", "freshness": "current",
        })
    return evidence


def inspect_evidence(items):
    """Apply the independent evidence rubric.

    When several deficiencies occur, apply missing, scope, freshness,
    and disagreement checks in that order.
    """
    refs = [item["ref"] for item in items]
    if len(refs) != len(set(refs)):
        raise ValueError("Evidence references must be unique")
    policies = [item for item in items if item["kind"] == "policy"]
    observations = [item for item in items if item["kind"] == "observation"]
    if len(policies) != 1 or len(items) != len(policies) + len(observations):
        raise ValueError("Expected one policy and zero or more observations")
    if any(item["outcome"] not in {"allow", "deny"} for item in items):
        raise ValueError("Invalid evidence outcome")
    if any(item["freshness"] not in {"current", "stale"} for item in observations):
        raise ValueError("Invalid observation freshness")
    if not observations:
        return "missing", "unavailable", "human_review", "missing_evidence"
    scope = policies[0]["scope"]
    if any(item["scope"] != scope for item in observations):
        return "scope_unresolved", "unavailable", "human_review", "scope_unresolved"
    if any(item["freshness"] == "stale" for item in observations):
        return "stale", "unavailable", "human_review", "stale_evidence"
    outcomes = {item["outcome"] for item in observations}
    if len(outcomes) > 1:
        return "disputed", "unavailable", "human_review", "conflicting_evidence"
    if policies[0]["outcome"] in outcomes:
        return "adequate", "consistent", "dismiss", "supported_consistency"
    return "adequate", "conflict", "escalate", "supported_conflict"


def canonical_records():
    records = []
    group_index = 0
    for split, size in GROUP_COUNTS.items():
        review_templates = ("disputed", "scope_unresolved") if split == "ood" else ("missing", "stale")
        for index in range(size):
            group_id = f"G{group_index:03d}"
            templates = ("conflict", "consistent", review_templates[index % 2])
            for ordinal, template in enumerate(templates):
                decision, reason, evidence_refs = CATALOG[template]
                records.append({
                    "case_id": f"{group_id}-{ordinal}",
                    "group_id": group_id,
                    "split": split,
                    "family": FAMILIES[group_index % len(FAMILIES)],
                    "template_id": template,
                    "fixture_version": "1",
                    "evidence": render_evidence(group_id, template, group_index),
                    "reviewed_oracle": {
                        "decision": decision, "reason_code": reason, "evidence_refs": list(evidence_refs)
                    },
                })
            group_index += 1
    return records


def review_catalog(records):
    """Fail closed on rule disagreement or split/record integrity errors."""
    seen_cases = set()
    group_splits = {}
    reviews = []
    for record in records:
        case_id, group_id, split = (record[key] for key in ("case_id", "group_id", "split"))
        if case_id in seen_cases or group_splits.setdefault(group_id, split) != split:
            raise ValueError(f"Duplicate case or group split leak for {case_id}")
        seen_cases.add(case_id)
        quality, _, decision, reason = inspect_evidence(record["evidence"])
        refs = sorted(item["ref"] for item in record["evidence"])
        independently_checked = {"decision": decision, "reason_code": reason, "evidence_refs": refs}
        if independently_checked != record["reviewed_oracle"]:
            raise ValueError(f"Evidence rubric disagrees with catalog for {case_id}")
        reviews.append({
            "case_id": case_id,
            "review_method": "fixed catalog plus rule-based cross-check",
            "evidence_quality": quality,
            "reviewed_oracle": independently_checked,
        })
    return reviews


def features(record, marker):
    if marker not in MARKERS:
        raise ValueError("Expected a fixed synthetic marker")
    quality, agreement, _, _ = inspect_evidence(record["evidence"])
    return (quality, agreement, marker)
