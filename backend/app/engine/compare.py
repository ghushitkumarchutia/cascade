from collections import defaultdict

from app.engine.types import (
    ENGINE_VERSION,
    Access,
    Evaluation,
    Gap,
    Grant,
    ItemKey,
    PairChange,
    Path,
    Prediction,
    Principal,
    PrincipalKey,
    RuleResult,
    Snapshot,
    VerificationResult,
    scope_keys,
)


def _origin(grant: Grant):
    return (
        grant.item_key,
        grant.permission_key,
        grant.principal_key,
        grant.source_kind,
        grant.view,
    )


def _routes(paths: tuple[Path, ...]) -> set:
    return {
        (_origin(p.grant), p.memberships, p.blocked_at) for p in paths if not p.gaps
    }


def _blocked_details(row: Access) -> set:
    return {
        (_origin(p.grant), p.grant.effective_role, p.memberships, p.blocked_at)
        for p in row.blocked_paths
        if not p.gaps
    }


def _change(before: Access | None, after: Access | None) -> str:
    if before is None or after is None:
        return "unresolved"
    if before.lower_rank and not after.upper_rank:
        if after.metadata is None:
            return "unresolved"
        return "partially_retained" if after.metadata else "fully_removed"
    if not before.upper_rank and after.lower_rank:
        return "gained"
    if after.lower_rank > before.upper_rank:
        return "upgraded"
    if before.lower_rank > after.upper_rank:
        prior, current = _routes(before.paths), _routes(after.paths)
        if current & prior and prior - current:
            return "partially_retained"
        return "downgraded"
    if before.lower_rank != before.upper_rank or after.lower_rank != after.upper_rank:
        return "unresolved"
    if after.lower_rank and _routes(before.paths) - _routes(after.paths):
        return "partially_retained"
    return "unchanged"


def _audience(grant: Grant, people: dict[PrincipalKey, Principal]):
    person = people.get(grant.principal_key)
    return (
        _origin(grant),
        grant.effective_role,
        grant.expiry,
        grant.discoverable,
        grant.requires_key,
        grant.deleted,
        grant.evidence,
        (person.kind, person.domain, person.affiliation) if person else None,
    )


def _index(snapshot: Snapshot, result: Evaluation, keys: set[ItemKey]):
    people = {p.key: p for p in snapshot.principals}
    items = {item.key: item for item in snapshot.items}
    pairs = {(a.subject_key, a.item_key): a for a in result.access}
    sources = defaultdict(list)
    for key, grant in result.exposures:
        if key in keys:
            sources[key].append(grant)
    coverage = defaultdict(list)
    for gap in result.gaps:
        if gap.group_key is None and gap.subject_key is None:
            coverage[gap.item_key].append(gap)
    return people, items, pairs, sources, coverage


def compare(
    before: Snapshot,
    after: Snapshot,
    baseline: Evaluation,
    current: Evaluation,
    root_key: ItemKey,
    subjects: tuple[PrincipalKey, ...] | None = None,
) -> tuple[PairChange, ...]:
    """Align by stable keys. Labels and provider ordering have no decision weight."""
    old = set(scope_keys(before, root_key))
    new = set(scope_keys(after, root_key))
    people, items, prior, grants, coverage = _index(before, baseline, old)
    fresh, seen, later, current_grants, current_coverage = _index(after, current, new)
    cohort = (
        set(subjects) if subjects is not None else {key for key, _ in (*prior, *later)}
    )
    common = old & new
    pairs = []
    ordered = sorted(cohort) or (None,)
    for key in sorted(old | new | {root_key}):
        left, right = items.get(key), seen.get(key)
        origins = tuple(grants[key])
        observed = tuple(current_grants[key])
        warnings = [
            *coverage[None],
            *coverage[key],
            *current_coverage[None],
            *current_coverage[key],
        ]
        diffs = []
        if key not in seen:
            warnings.append(Gap("missing_item", key))
            diffs.append("missing_item")
        elif key not in items:
            diffs.append("new_item")
        else:
            if (left.drive_key, left.parent_key) != (right.drive_key, right.parent_key):
                diffs.append("moved")
            if left.kind != right.kind or (key in old) != (key in new):
                diffs.append("scope")
            if left.limited != right.limited:
                if None in (left.limited, right.limited):
                    warnings.append(Gap("unknown_boundary", key))
                else:
                    diffs.append("limited")
        if key in common:
            if not left.inspected or not right.inspected:
                warnings.append(Gap("uninspected", key))
            expected = {_audience(g, people) for g in origins}
            actual = {_audience(g, fresh) for g in observed}
            # An unreadable ACL cannot establish that a grant was revoked.
            if expected != actual and not warnings:
                diffs.append("exposure")

        for person in ordered:
            previous = prior.get((person, key)) if key in old else None
            present = later.get((person, key)) if key in new else None
            gaps = list(warnings)
            changes = list(diffs)
            for row in (previous, present):
                if row:
                    gaps.extend(row.gaps)
            if person and key in common and (previous is None or present is None):
                gaps.append(Gap("missing_person_item", key, subject_key=person))
            if previous and present:
                if (
                    previous.lower_rank > present.upper_rank
                    or present.lower_rank > previous.upper_rank
                ):
                    changes.append("role")
                if (
                    previous.metadata is not None
                    and present.metadata is not None
                    and previous.metadata != present.metadata
                ):
                    changes.append("metadata")
                if not gaps:
                    if _routes(previous.paths) != _routes(present.paths):
                        changes.append("paths")
                    if _blocked_details(previous) != _blocked_details(present):
                        changes.append("blocked_paths")
            pairs.append(
                PairChange(
                    person,
                    key,
                    previous,
                    present,
                    _change(previous, present) if person else "unchanged",
                    tuple(changes),
                    tuple(dict.fromkeys(gaps)),
                    origins,
                    observed,
                    left,
                    right,
                )
            )
    return tuple(pairs)


def _roster(snapshot: Snapshot, roots: set[PrincipalKey]):
    edges = defaultdict(list)
    for edge in snapshot.memberships:
        if edge.status != "blocked":
            edges[edge.group_key].append(edge)
    groups = set()
    roster = set()
    gaps = []
    pending = sorted(roots)
    while pending:
        key = pending.pop()
        if key in groups:
            continue
        groups.add(key)
        for edge in edges[key]:
            if edge.status != "active" or not edge.member_key:
                gaps.append(Gap(edge.status, group_key=key))
            else:
                roster.add(edge)
                if edge.member_kind == "group":
                    pending.append(edge.member_key)
    gaps.extend(g for g in snapshot.gaps if g.group_key in groups)
    return roster, groups, gaps


def verification_result(
    prediction: Prediction,
    observed: Snapshot,
    evaluation: Evaluation,
    policy: RuleResult,
) -> VerificationResult:
    """Combine frozen-vs-observed agreement with independently checked fresh rules."""
    if prediction.engine_version != ENGINE_VERSION:
        raise ValueError("Unsupported prediction version")
    if prediction.rules and (
        policy.root_key != prediction.proposal.root_key
        or set(policy.rules) != set(prediction.rules)
    ):
        raise ValueError("Check the saved rule definitions on the selected root")
    if {r.id for r in prediction.rules} != {key for key, _ in policy.outcomes}:
        raise ValueError("Observed rule IDs must match the saved requirements")
    changes = compare(
        prediction.snapshot,
        observed,
        prediction.evaluation,
        evaluation,
        prediction.proposal.root_key,
        prediction.subjects,
    )
    groups = {
        p.key
        for s in (prediction.snapshot, observed)
        for p in s.principals
        if p.kind == "group"
    }
    relevant = {r.subject_key for r in prediction.rules if r.subject_key in groups}
    relevant.update(
        grant.principal_key
        for pair in changes
        for grant in (*pair.before_exposures, *pair.after_exposures)
        if grant.principal_key in groups
    )
    original, old_groups, before_gaps = _roster(prediction.snapshot, relevant)
    latest, fresh_groups, after_gaps = _roster(observed, relevant)
    hidden = {g.group_key for g in (*before_gaps, *after_gaps)}
    # A missing, unreadable parent edge also hides everything reachable only through it.
    comparable = (old_groups & fresh_groups) - hidden
    drift = tuple(
        sorted(
            (m for m in original ^ latest if m.group_key in comparable),
            key=lambda m: (m.group_key, m.member_key, m.member_kind),
        )
    )
    gaps = [*before_gaps, *after_gaps]
    different = bool(drift)
    for row in changes:
        gaps.extend(row.gaps)
        different |= any(d != "missing_item" for d in row.differences)
    if observed.observed_at <= prediction.snapshot.observed_at:
        gaps.append(Gap("no_fresh_observation", prediction.proposal.root_key))
    if not changes:
        gaps.append(Gap("missing_scope", prediction.proposal.root_key))
    agreement = "different" if different else "inconclusive" if gaps else "match"
    gaps.extend(policy.gaps)
    return VerificationResult(
        agreement,
        policy,
        "incomplete" if gaps else "complete",
        changes,
        tuple(dict.fromkeys(gaps)),
        drift,
    )
