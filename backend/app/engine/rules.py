from collections import defaultdict

from app.engine.groups import membership_index, membership_paths
from app.engine.types import (
    Access,
    Conflict,
    Evaluation,
    Finding,
    Gap,
    Grant,
    ItemKey,
    Membership,
    Principal,
    PrincipalKey,
    Role,
    Rule,
    RuleResult,
    Snapshot,
    Verdict,
    scope_gaps,
    scope_keys,
)

type _Witness = tuple[Membership, ...]
type _Cohort = tuple[dict[PrincipalKey, _Witness], tuple[Gap, ...]]


def _cohorts(
    snapshot: Snapshot,
    people: dict[PrincipalKey, Principal],
    subjects: set[PrincipalKey],
) -> dict[PrincipalKey, _Cohort]:
    members, gaps = membership_index(snapshot, people)
    groups = {}
    for key in sorted(subjects):
        principal = people.get(key)
        if not principal or principal.kind != "group":
            continue
        chains, issues = membership_paths(key, None, members, gaps)
        reachable = {}
        for chain in chains:
            reachable.setdefault(chain[0].member_key, chain)
        if not issues and not any(people[k].kind == "user" for k in reachable):
            issues = (Gap("empty_group", group_key=key),)
        groups[key] = reachable, issues
    return groups


def _bounds(rule: Rule) -> tuple[Role, Role]:
    if rule.kind == "retain":
        return Role.VIEWER, Role.MANAGER
    if rule.kind == "lose":
        return Role.NONE, Role.NONE
    if rule.kind == "minimum":
        return rule.threshold, Role.MANAGER
    return Role.NONE, rule.threshold


def _targets(rule: Rule, groups: dict[PrincipalKey, _Cohort]):
    if rule.subject_key in groups:
        reachable, issues = groups[rule.subject_key]
        users = {
            key: chain
            for key, chain in reachable.items()
            if chain[0].member_kind == "user"
        }
        return users, issues
    return {rule.subject_key: ()}, ()


def _items(rule: Rule, root: ItemKey, keys: tuple[ItemKey, ...]):
    return (root,) if rule.scope == "root" else keys


def _validate(rules: tuple[Rule, ...]) -> None:
    if len({r.id for r in rules}) != len(rules):
        raise ValueError("Rule IDs must be unique")


def find_conflicts(
    snapshot: Snapshot, root_key: ItemKey, rules: tuple[Rule, ...]
) -> tuple[Conflict, ...]:
    _validate(rules)
    keys = scope_keys(snapshot, root_key)
    groups = _cohorts(
        snapshot, snapshot.identities(), {r.subject_key for r in rules if r.subject_key}
    )
    constraints = defaultdict(list)
    for rule in rules:
        if rule.subject_key is None:
            continue
        users, _ = _targets(rule, groups)
        for subject, chain in users.items():
            for item in _items(rule, root_key, keys):
                constraints[subject, item].append((rule, chain))

    conflicts = []
    for (subject, item), entries in sorted(constraints.items()):
        minimum, low_chain = max(entries, key=lambda e: _bounds(e[0])[0])
        maximum, high_chain = min(entries, key=lambda e: _bounds(e[0])[1])
        lower, upper = _bounds(minimum)[0], _bounds(maximum)[1]
        if lower > upper:
            conflicts.append(
                Conflict(
                    subject,
                    item,
                    lower,
                    upper,
                    (minimum.id, maximum.id),
                    tuple(dict.fromkeys((*low_chain, *high_chain))),
                )
            )
    return tuple(conflicts)


def _rank_finding(rule: Rule, row: Access, witness: _Witness) -> Finding | None:
    minimum, maximum = _bounds(rule)
    if row.lower_rank >= minimum and row.upper_rank <= maximum:
        return None
    failed = row.upper_rank < minimum or row.lower_rank > maximum
    too_low = row.lower_rank < minimum
    if too_low:
        candidates = (*row.paths, *row.blocked_paths)
        action = "add_direct_root_grant" if failed else "confirm_missing_paths"
    else:
        candidates = tuple(p for p in row.paths if not failed or not p.gaps)
        action = "review_origin_grant" if failed else "inspect_possible_path"
    source = max(
        (p for p in candidates if p.grant.view != "metadata"),
        key=lambda p: p.grant.effective_role or Role.MANAGER,
        default=None,
    )
    return Finding(
        rule,
        row.item_key,
        row.subject_key,
        "failed" if failed else "unresolved",
        "below_minimum" if too_low else "above_maximum",
        action,
        row.lower_rank,
        row.upper_rank,
        source.grant if source else None,
        source.memberships if source and source.memberships else witness,
        row.gaps,
    )


def _audience(
    rule: Rule,
    item: ItemKey,
    grant: Grant,
    people: dict[PrincipalKey, Principal],
    groups: dict[PrincipalKey, _Cohort],
    conditional: bool,
) -> Finding | None:
    owner = people.get(grant.principal_key)
    public = rule.kind == "no_public"
    if not owner:
        return Finding(
            rule,
            item,
            grant.principal_key,
            "unresolved",
            "unknown_audience",
            "identify_audience",
            source=grant,
            gaps=(Gap("unknown_audience", item),),
        )
    person = owner.key
    witness = ()
    gaps = ()
    if not owner.matches_grant(grant):
        return Finding(
            rule,
            item,
            owner.key,
            "unresolved",
            "ambiguous_identity",
            "identify_audience",
            source=grant,
            gaps=(Gap("ambiguous_identity", item),),
        )
    if owner.kind == "anyone":
        reason = "public_copy" if grant.view == "published" else "anyone"
    elif public:
        return None
    elif grant.deleted or grant.evidence != "confirmed":
        reason = "unknown_audience"
    elif owner.affiliation == "external":
        reason = "external_grant"
    elif owner.kind == "group":
        reachable, gaps = groups[owner.key]
        external = next(
            (k for k in reachable if people[k].affiliation == "external"), None
        )
        if external:
            person = external
            witness = reachable[external]
            reason = "external_member"
        elif (
            gaps
            or owner.affiliation == "unknown"
            or any(people[k].affiliation == "unknown" for k in reachable)
        ):
            reason = "unknown_group_audience"
        else:
            return None
    elif owner.affiliation == "unknown" or (
        owner.kind == "domain" and not owner.domain
    ):
        reason = "unknown_affiliation"
    else:
        return None
    certain = (
        not conditional
        and not reason.startswith("unknown")
        and grant.evidence == "confirmed"
        and not grant.deleted
        and grant.effective_role not in (None, Role.NONE)
        and grant.view in (None, "published", "metadata")
    )
    if not certain and not gaps:
        gaps = (
            Gap(reason if reason.startswith("unknown") else "uncertain_exposure", item),
        )
    return Finding(
        rule,
        item,
        person,
        "failed" if certain else "unresolved",
        reason,
        "review_group_member" if witness else "review_audience",
        source=grant,
        memberships=witness,
        gaps=gaps,
    )


def _alternate(
    rule: Rule,
    item: ItemKey,
    key: PrincipalKey,
    grant: Grant,
    people: dict[PrincipalKey, Principal],
    groups: dict[PrincipalKey, _Cohort],
    conditional: bool,
) -> Finding | None:
    owner = people.get(grant.principal_key)
    if not owner:
        return Finding(
            rule,
            item,
            key,
            "unresolved",
            "unknown_audience",
            "identify_audience",
            source=grant,
            gaps=(Gap("unknown_audience", item),),
        )

    # A group has an ACL even if its roster is unavailable or empty.
    group_cap = (
        rule.subject_key == owner.key
        and owner.kind == "group"
        and rule.kind in ("lose", "maximum")
    )
    if group_cap:
        if rule.kind == "maximum" and grant.view == "published":
            return None
        if (
            grant.effective_role is not None
            and grant.effective_role <= _bounds(rule)[1]
        ):
            return None
    elif rule.kind != "lose" or grant.view != "published":
        return None
    possible = conditional
    chain = ()
    identified = owner.matches_grant(grant)
    possible |= not identified
    if identified and owner.kind == "user" and owner.key != key:
        return None
    if owner.kind == "group" and not group_cap:
        members, gaps = groups[owner.key]
        if key not in members and not gaps and identified:
            return None
        possible |= key not in members
        chain = members.get(key, ())
    if owner.kind == "domain":
        subject = people.get(key)
        member = subject.matches_domain(owner) if subject else None
        if member is False:
            return None
        possible |= member is None
    if grant.deleted or grant.evidence != "confirmed" or not grant.effective_role:
        possible = True
    return Finding(
        rule,
        item,
        key,
        "unresolved" if possible else "failed",
        "group_grant" if group_cap else "published_copy",
        "review_origin_grant" if group_cap else "review_publication",
        source=grant,
        memberships=chain,
        gaps=(Gap("uncertain_exposure", item, subject_key=key),) if possible else (),
    )


def _verdict(findings: list[Finding]) -> Verdict:
    if any(f.status == "failed" for f in findings):
        return "failed"
    return "unresolved" if findings else "passed"


def check_rules(
    snapshot: Snapshot,
    evaluation: Evaluation,
    root_key: ItemKey,
    rules: tuple[Rule, ...],
    *,
    expected_items: tuple[ItemKey, ...] = (),
) -> RuleResult:
    evaluation.require_facts(snapshot)
    _validate(rules)
    if not rules:
        return RuleResult("unevaluated")
    observed = set(scope_keys(snapshot, root_key))
    keys = tuple(sorted(observed.union(expected_items))) or (root_key,)
    people = snapshot.identities()
    items = {i.key: i for i in snapshot.items}
    access = {(row.subject_key, row.item_key): row for row in evaluation.access}
    grants = defaultdict(list)
    possible = set(evaluation.possible_exposures)
    for item, grant in evaluation.exposures:
        if item in observed:
            grants[item].append(grant)
    group_keys = {r.subject_key for r in rules if r.subject_key}
    group_keys.update(g.principal_key for rows in grants.values() for g in rows)
    groups = _cohorts(snapshot, people, group_keys)

    coverage_gaps = defaultdict(list)
    for gap in evaluation.gaps:
        if gap.group_key is None and gap.subject_key is None:
            coverage_gaps[gap.item_key].append(gap)
    detached = scope_gaps(snapshot, root_key, evaluation)
    findings = []
    outcomes = []
    gaps = []
    for rule in rules:
        users, unseen = _targets(rule, groups)
        issues = []
        for item in _items(rule, root_key, keys):
            coverage = (*coverage_gaps[None], *coverage_gaps[item])
            if item == root_key and rule.scope == "subtree":
                coverage = tuple(dict.fromkeys((*coverage, *detached)))
            if item not in observed or not items[item].inspected or coverage:
                problems = coverage or (Gap("incomplete_scope", item),)
                issues.append(
                    Finding(
                        rule,
                        item,
                        rule.subject_key,
                        "unresolved",
                        "incomplete_scope",
                        "inspect_scope",
                        gaps=problems,
                    )
                )
            if item not in observed:
                continue
            if unseen:
                issues.append(
                    Finding(
                        rule,
                        item,
                        rule.subject_key,
                        "unresolved",
                        "incomplete_group",
                        "inspect_membership",
                        gaps=unseen,
                    )
                )
            if rule.subject_key is None:
                for grant in grants[item]:
                    finding = _audience(
                        rule, item, grant, people, groups, (item, grant) in possible
                    )
                    if finding:
                        issues.append(finding)
                continue

            if rule.subject_key in groups:
                for grant in grants[item]:
                    if (
                        grant.principal_key == rule.subject_key
                        and grant.view != "metadata"
                    ):
                        finding = _alternate(
                            rule,
                            item,
                            rule.subject_key,
                            grant,
                            people,
                            groups,
                            (item, grant) in possible,
                        )
                        if finding:
                            issues.append(finding)
            for key, witness in users.items():
                row = access.get((key, item))
                if row is None:
                    issues.append(
                        Finding(
                            rule,
                            item,
                            key,
                            "unresolved",
                            "missing_access",
                            "evaluate_subject",
                            memberships=witness,
                            gaps=(Gap("missing_access", item, subject_key=key),),
                        )
                    )
                    continue
                gaps.extend(row.gaps)
                finding = _rank_finding(rule, row, witness)
                if finding:
                    issues.append(finding)
                if rule.kind == "lose":
                    for grant in grants[item]:
                        if grant.view == "published":
                            alternate = _alternate(
                                rule,
                                item,
                                key,
                                grant,
                                people,
                                groups,
                                (item, grant) in possible,
                            )
                            if alternate:
                                issues.append(alternate)
        outcomes.append((rule.id, _verdict(issues)))
        findings.extend(issues)
        gaps.extend(gap for finding in issues for gap in finding.gaps)
    return RuleResult(
        _verdict(findings),
        tuple(outcomes),
        tuple(findings),
        tuple(dict.fromkeys(gaps)),
        rules,
        root_key,
        _evidence=evaluation,
    )
