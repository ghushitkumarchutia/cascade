from app.engine.compare import compare, verification_result
from app.engine.evaluate import evaluate
from app.engine.proposal import apply_proposal
from app.engine.rules import check_rules
from app.engine.types import (
    ENGINE_VERSION,
    Grant,
    GrantChange,
    Item,
    Membership,
    Prediction,
    Principal,
    Proposal,
    Role,
    Rule,
    RuleResult,
    Snapshot,
    scope_keys,
)


def _predict(lab, proposal, rules, at):
    subjects = tuple(p.key for p in lab.principals if p.kind == "user")
    baseline = evaluate(lab, subjects, at)
    draft = apply_proposal(lab, proposal)
    result = evaluate(draft, subjects, at)
    changes = compare(lab, draft, baseline, result, proposal.root_key, subjects)
    return Prediction("lab-before", proposal, subjects, rules, draft, result, changes)


def _verify(prediction, observed):
    result = evaluate(observed, prediction.subjects, observed.observed_at)
    policy = check_rules(
        observed,
        result,
        prediction.proposal.root_key,
        prediction.rules,
        expected_items=scope_keys(prediction.snapshot, prediction.proposal.root_key),
    )
    return verification_result(prediction, observed, result, policy)


def _row(report, subject, item):
    return next(
        r for r in report.changes if r.subject_key == subject and r.item_key == item
    )


def test_unrepaired_preview_has_three_failures_and_independent_file_paths(
    lab, proposal, rules, at
):
    partial = apply_proposal(lab, Proposal(proposal.root_key, limited=True))
    subjects = tuple(r.subject_key for r in rules)
    result = evaluate(partial, subjects, at)
    policy = check_rules(partial, result, proposal.root_key, rules)
    assert [state for _, state in policy.outcomes] == ["failed", "failed", "failed"]
    fixed = _predict(lab, proposal, rules, at)
    assert fixed.engine_version == ENGINE_VERSION
    preview = {(r.subject_key, r.item_key): r for r in fixed.changes}
    assert len(preview) == 12
    assert {person for person, _ in preview} == set(fixed.subjects)
    assert {item for _, item in preview} == {"records", "notes", "consent"}
    consent = preview["arun", "consent"]
    assert consent.change == "partially_retained"
    assert consent.before.lower_rank == Role.CONTRIBUTOR
    assert consent.after.lower_rank == Role.VIEWER
    assert consent.after.paths[0].grant.item_key == "consent"
    assert consent.after.blocked_paths[0].grant.item_key == "department"
    assert consent.after.blocked_paths[0].blocked_at == "records"
    assert preview["arun", "notes"].change == "fully_removed"
    assert "paths" in preview["bea", "records"].differences
    assert preview["bea", "notes"].after.lower_rank == Role.CONTRIBUTOR


def test_independent_observation_matches_but_two_requirements_fail(
    lab, proposal, rules, observations, at
):
    preview = _predict(lab, proposal, rules, at)
    observed = observations["planned"]
    assert observed.observed_at > lab.observed_at
    assert observed != preview.snapshot
    actual = _verify(preview, observed)
    assert (actual.agreement, actual.policy.status) == ("match", "failed")
    assert actual.coverage == "complete" and not actual.verified
    assert [state for _, state in actual.policy.outcomes] == [
        "failed",
        "failed",
        "passed",
    ]
    assert {
        (f.subject_key, f.item_key, f.source.principal_key)
        for f in actual.policy.findings
    } == {("arun", "consent", "arun"), ("sam", "notes", "alumni")}
    assert all(not pair.differences for pair in actual.changes)
    assert _verify(preview, observed) == actual


def test_two_extra_manual_changes_satisfy_policy_but_disagree_with_prediction(
    lab, proposal, rules, observations, at
):
    preview = _predict(lab, proposal, rules, at)
    match = _verify(preview, observations["planned"])
    actual = _verify(preview, observations["extra"])
    assert (actual.agreement, actual.policy.status) == ("different", "passed")
    assert actual.coverage == "complete" and not actual.verified
    assert {row.item_key for row in actual.changes if row.differences} == {
        "consent",
        "notes",
    }
    assert _row(actual, "arun", "consent").change == "fully_removed"
    assert _row(actual, "sam", "notes").change == "fully_removed"
    assert "exposure" in _row(actual, "arun", "consent").differences
    assert actual.policy.findings == ()
    assert (actual.changed_pair_count, actual.changed_person_count) == (2, 2)
    assert match == _verify(preview, observations["planned"])
    assert preview.evaluation.for_pair("arun", "consent").lower_rank == Role.VIEWER


def test_hidden_observation_preserves_known_failure_without_asserting_drift(
    lab, proposal, rules, observations, at
):
    preview = _predict(lab, proposal, rules, at)
    result = _verify(preview, observations["incomplete"])
    assert result.agreement == "inconclusive"
    assert result.coverage == "incomplete" and not result.verified
    assert not result.membership_changes
    assert [status for _, status in result.policy.outcomes] == [
        "failed",
        "unresolved",
        "passed",
    ]
    assert result.policy.status == "failed"
    sam = _row(result, "sam", "notes")
    assert sam.change == "unresolved" and sam.gaps
    assert (sam.after.lower_rank, sam.after.upper_rank) == (Role.NONE, Role.VIEWER)
    assert not _row(result, "arun", "consent").gaps
    assert any(
        f.subject_key == "arun" and f.status == "failed" for f in result.policy.findings
    )


def test_training_is_verified_only_for_its_scope_time_and_evaluated_rules(
    lab, rules, observations, at
):
    training = Proposal(
        "training", True, (GrantChange("add", "bea", Role.CONTRIBUTOR),)
    )
    chosen = (rules[0], rules[2])
    saved = _predict(lab, training, chosen, at)
    report = _verify(saved, observations["planned"])
    assert report.verified and not report.gaps
    assert (report.agreement, report.policy.status, report.coverage) == (
        "match",
        "passed",
        "complete",
    )
    assert {x.item_key for x in report.changes} == {"training", "guide"}
    assert _verify(saved, observations["incomplete"]).verified
    empty = _verify(_predict(lab, training, (), at), observations["planned"])
    assert empty.agreement == "match" and empty.policy == RuleResult("unevaluated")
    assert not empty.verified


def test_same_viewer_from_a_new_source_is_a_real_mismatch(
    lab, proposal, rules, observations, at
):
    original = _predict(lab, proposal, rules, at)
    planned = observations["planned"]
    fresh = Snapshot(
        planned.observed_at,
        planned.items,
        planned.principals,
        (
            *(g for g in planned.grants if g.principal_key != "alumni"),
            Grant("notes", "sam", "perm-104", Role.VIEWER),
        ),
        planned.memberships,
    )
    report = _verify(original, fresh)
    assert report.agreement == "different"
    row = _row(report, "sam", "notes")
    assert row.before.lower_rank == row.after.lower_rank == Role.VIEWER
    assert {"paths", "exposure"} <= set(row.differences)
    assert row.before.paths[0].memberships and not row.after.paths[0].memberships
    assert report.policy.status == "failed"


def test_missing_item_is_missing_evidence_not_zero(
    lab, proposal, rules, observations, at
):
    planned = observations["planned"]
    missing = Snapshot(
        planned.observed_at,
        tuple(i for i in planned.items if i.key != "notes"),
        planned.principals,
        tuple(g for g in planned.grants if g.item_key != "notes"),
        planned.memberships,
    )
    forecast = _predict(lab, proposal, rules, at)
    report = _verify(forecast, missing)
    assert report.agreement == "inconclusive" and not report.verified
    sam = _row(report, "sam", "notes")
    assert sam.before.lower_rank == Role.VIEWER
    assert sam.after is None and sam.change == "unresolved"
    assert "missing_item" in sam.differences and sam.gaps
    assert dict(report.policy.outcomes)["sam-out"] == "unresolved"
    assert report.policy.status == "failed"


def test_labels_do_not_change_identity_but_moves_and_new_items_are_visible(
    lab, proposal, rules, observations, at
):
    planned = observations["planned"]
    forecast = _predict(lab, proposal, rules, at)
    renamed = Item("consent", "lab", "records", "file", "Renamed.xlsx")
    items = tuple(renamed if i.key == renamed.key else i for i in planned.items)
    same = Snapshot(
        planned.observed_at,
        items,
        planned.principals,
        planned.grants,
        planned.memberships,
    )
    assert _verify(forecast, same).agreement == "match"
    nested = Item("nested", "lab", "records", "folder", "New branch")
    moved = Item("consent", "lab", "nested", "file", "Renamed.xlsx")
    current = Snapshot(
        planned.observed_at,
        (nested, *(moved if i.key == moved.key else i for i in items)),
        planned.principals,
        planned.grants,
        planned.memberships,
    )
    report = _verify(forecast, current)
    assert report.agreement == "different"
    assert "moved" in _row(report, "arun", "consent").differences
    assert "new_item" in _row(report, "bea", "nested").differences
    assert _row(report, "bea", "nested").before is None


def test_current_group_membership_changes_policy_but_retains_original_subjects(
    lab, proposal, rules, observations, at
):
    planned = observations["planned"]
    preview = _predict(lab, proposal, rules, at)
    updated = Membership("alumni", "arun", "user")
    current = Snapshot(
        planned.observed_at,
        planned.items,
        planned.principals,
        planned.grants,
        (updated, *(e for e in planned.memberships if e.group_key != "alumni")),
    )
    result = _verify(preview, current)
    assert result.agreement == "different" and updated in result.membership_changes
    assert _row(result, "sam", "notes").after.upper_rank == Role.NONE
    assert _row(result, "arun", "notes").after.lower_rank == Role.VIEWER
    assert dict(result.policy.outcomes)["sam-out"] == "passed"


def test_unreadable_group_does_not_hide_confirmed_drift(
    lab, proposal, rules, observations, at
):
    incomplete = observations["incomplete"]
    drift = Snapshot(
        incomplete.observed_at,
        incomplete.items,
        incomplete.principals,
        tuple(g for g in incomplete.grants if g.principal_key != "arun"),
        incomplete.memberships,
        incomplete.gaps,
    )
    report = _verify(_predict(lab, proposal, rules, at), drift)
    assert report.agreement == "different"
    assert report.coverage == "incomplete"
    assert "exposure" in _row(report, "arun", "consent").differences
    assert not report.verified and _row(report, "sam", "notes").gaps


def test_inaccessible_item_does_not_prove_a_grant_was_removed(
    lab, proposal, rules, observations, at
):
    observed = observations["planned"]
    unreadable = Snapshot(
        observed.observed_at,
        tuple(
            Item(i.key, i.drive_key, i.parent_key, i.kind, i.label, inspected=False)
            if i.key == "consent"
            else i
            for i in observed.items
        ),
        observed.principals,
        tuple(g for g in observed.grants if g.item_key != "consent"),
        observed.memberships,
    )
    report = _verify(_predict(lab, proposal, rules, at), unreadable)
    assert report.agreement == "inconclusive"
    assert _row(report, "arun", "consent").change == "unresolved"
    assert report.policy.status == "failed"
    assert dict(report.policy.outcomes)["arun-out"] == "unresolved"


def test_changed_inherited_origin_is_visible_even_behind_a_boundary(
    lab, proposal, rules, observations, at
):
    planned = observations["planned"]
    as_seen = Snapshot(
        planned.observed_at,
        planned.items,
        planned.principals,
        (
            Grant("department", "team", "perm-201", Role.VIEWER),
            *(g for g in planned.grants if g.item_key != "department"),
        ),
        planned.memberships,
    )
    saved = _predict(lab, proposal, rules, at)
    report = _verify(saved, as_seen)
    sam = _row(report, "arun", "notes")
    assert sam.before.upper_rank == sam.after.upper_rank == Role.NONE
    assert report.agreement == "different" and "blocked_paths" in sam.differences


def test_changes_are_keyed_by_audience_even_with_an_empty_user_cohort(lab, at):
    regular = Snapshot(
        lab.observed_at,
        lab.items,
        (*lab.principals, Principal("public", "anyone", "Public")),
        (
            *lab.grants,
            Grant("notes", "public", "public-id", Role.VIEWER, discoverable=True),
        ),
        lab.memberships,
    )
    link = Snapshot(
        regular.observed_at,
        regular.items,
        regular.principals,
        (
            *lab.grants,
            Grant("notes", "public", "public-id", Role.VIEWER, discoverable=False),
        ),
        regular.memberships,
    )
    result = compare(
        regular, link, evaluate(regular, (), at), evaluate(link, (), at), "records"
    )
    assert [(r.subject_key, r.item_key) for r in result if r.differences] == [
        (None, "notes")
    ]


def test_missing_coverage_and_fresh_rule_failures_are_independent(
    lab, proposal, rules, observations, at
):
    visible = observations["extra"]
    scoped = Snapshot(
        visible.observed_at,
        tuple(i for i in visible.items if i.key != "notes"),
        visible.principals,
        tuple(g for g in visible.grants if g.item_key != "notes"),
        visible.memberships,
    )
    saved = _predict(lab, proposal, rules, at)
    report = _verify(saved, scoped)
    assert report.policy.status == "unresolved"
    assert report.agreement == "different" and report.coverage == "incomplete"
    assert report.gaps and not report.verified


def test_group_rule_uses_the_fresh_roster_for_an_original_person(
    lab, proposal, observations, at
):
    observed = observations["planned"]
    group_rule = Rule("former", "lose", "team", scope="root")
    saved = _predict(lab, proposal, (group_rule,), at)
    restricted = Snapshot(
        observed.observed_at,
        observed.items,
        observed.principals,
        observed.grants,
        tuple(e for e in observed.memberships if e.member_key != "bea"),
    )
    result = _verify(saved, restricted)
    assert result.agreement == "different"
    assert result.membership_changes
    assert result.policy.status == "passed"
    assert _row(result, "bea", "notes").after.lower_rank == Role.CONTRIBUTOR


def test_reordered_fresh_claims_and_duplicate_rows_are_equivalent(
    lab, proposal, rules, observations, at
):
    real = observations["planned"]
    reordered = Snapshot(
        real.observed_at,
        tuple(reversed(real.items)),
        tuple(reversed(real.principals)),
        tuple(reversed(real.grants)) * 2,
        tuple(reversed(real.memberships)) * 2,
    )
    prediction = _predict(lab, proposal, rules, at)
    assert _verify(prediction, reordered) == _verify(prediction, real)


def test_saved_definition_and_scope_are_checked_even_when_the_rule_id_is_reused(
    lab, proposal, rules, observations, at
):
    saved = _predict(lab, proposal, rules, at)
    fresh = observations["planned"]
    rows = evaluate(fresh, saved.subjects, fresh.observed_at)
    altered = Rule(rules[0].id, "retain", "bea")
    for root, definitions in (
        ("training", rules),
        ("records", (altered, *rules[1:])),
    ):
        other = check_rules(fresh, rows, root, definitions)
        try:
            verification_result(saved, fresh, rows, other)
        except ValueError:
            continue
        raise AssertionError("Observed verdicts must apply to the frozen policy")


def test_an_older_observation_cannot_prove_fresh_verification(
    lab, rules, observations, at
):
    case = Proposal("training", True, (GrantChange("add", "bea", Role.CONTRIBUTOR),))
    prediction = _predict(lab, case, (rules[0], rules[2]), at)
    earlier = observations["planned"]
    old_clock = Snapshot(
        lab.observed_at,
        earlier.items,
        earlier.principals,
        earlier.grants,
        earlier.memberships,
    )
    stale = _verify(prediction, old_clock)
    assert stale.policy.status == "passed"
    assert stale.agreement == "inconclusive" and not stale.verified
    assert any(g.reason == "no_fresh_observation" for g in stale.gaps)


def test_a_missing_saved_person_is_inconclusive_without_a_fresh_access_result(
    lab, proposal, rules, observations, at
):
    saved = _predict(lab, proposal, rules, at)
    scan = observations["planned"]
    incomplete = evaluate(scan, ("bea", "sam", "mina"), scan.observed_at)
    actual = check_rules(scan, incomplete, proposal.root_key, rules)
    report = verification_result(saved, scan, incomplete, actual)
    gap = _row(report, "arun", "consent")
    assert gap.after is None and gap.change == "unresolved"
    assert gap.paths is None and gap.blocked_paths is None
    assert report.agreement == "inconclusive"
    assert dict(report.policy.outcomes)["arun-out"] == "unresolved"


def test_role_changes_are_distinct_from_removing_one_of_two_paths(
    proposal, observations
):
    fresh = observations["planned"]
    selected = ("arun",)
    original = evaluate(fresh, selected, fresh.observed_at)
    stronger = Snapshot(
        fresh.observed_at,
        fresh.items,
        fresh.principals,
        (
            *(g for g in fresh.grants if g.principal_key != "arun"),
            Grant("consent", "arun", "perm-102", Role.COMMENTER),
        ),
        fresh.memberships,
    )
    higher = evaluate(stronger, selected, fresh.observed_at)
    up = compare(fresh, stronger, original, higher, proposal.root_key)
    down = compare(stronger, fresh, higher, original, proposal.root_key)
    assert next(c for c in up if c.item_key == "consent").change == "upgraded"
    assert next(c for c in down if c.item_key == "consent").change == "downgraded"


def test_saved_rule_ids_cannot_reuse_a_passing_verdict_from_another_scan(
    lab, proposal, rules, observations, at
):
    saved = _predict(lab, proposal, rules, at)
    planned = observations["planned"]
    extra = observations["extra"]
    actual = evaluate(planned, saved.subjects, planned.observed_at)
    other = evaluate(extra, saved.subjects, extra.observed_at)
    policy = check_rules(extra, other, proposal.root_key, rules)
    assert policy.status == "passed"
    for result in (actual, other):
        try:
            verification_result(saved, planned, result, policy)
        except ValueError:
            continue
        raise AssertionError(
            "Fresh facts, access, and policy must describe the same scan"
        )


def test_uncertain_inheritance_is_not_confirmed_acl_drift(lab, observations, at):
    def boundary(facts, limited):
        return Snapshot(
            facts.observed_at,
            tuple(
                Item(i.key, i.drive_key, i.parent_key, i.kind, i.label, limited)
                if i.key == "records"
                else i
                for i in facts.items
            ),
            facts.principals,
            facts.grants,
            facts.memberships,
        )

    unknown = boundary(lab, None)
    saved = _predict(unknown, Proposal("records"), (Rule("public", "no_public"),), at)
    current = observations["planned"]
    restricted = Snapshot(
        current.observed_at, current.items, lab.principals, lab.grants, lab.memberships
    )
    result = _verify(saved, restricted)
    assert result.agreement == "inconclusive" and not result.verified
    assert result.coverage == "incomplete"
    assert not any("exposure" in change.differences for change in result.changes)

    without_direct_grant = Snapshot(
        restricted.observed_at,
        restricted.items,
        restricted.principals,
        tuple(g for g in restricted.grants if g.principal_key != "arun"),
        restricted.memberships,
    )
    drift = _verify(saved, without_direct_grant)
    assert drift.agreement == "different" and drift.coverage == "incomplete"
    assert "exposure" in _row(drift, "arun", "consent").differences


def test_group_member_affiliation_change_is_observed_even_with_stable_paths(
    lab, proposal, observations, at
):
    saved = _predict(lab, proposal, (Rule("staff", "no_external"),), at)
    observed = observations["planned"]
    people = tuple(
        Principal(
            p.key,
            p.kind,
            p.label,
            "external",
            p.permission_key,
            p.directory_key,
            p.domain,
        )
        if p.key == "sam"
        else p
        for p in observed.principals
    )
    fresh = Snapshot(
        observed.observed_at,
        observed.items,
        people,
        observed.grants,
        observed.memberships,
    )
    report = _verify(saved, fresh)
    assert report.policy.status == "failed" and report.agreement == "different"
    assert {edge.member_key for edge in report.membership_changes} == {"sam"}
    assert report.changed_pair_count == 0


def test_verification_cannot_certify_a_disputed_directory_id_without_personal_rules(
    lab, proposal, observations, at
):
    draft = apply_proposal(lab, proposal)
    rules = (Rule("link", "no_public"),)
    saved = Prediction("before", proposal, (), rules, draft, evaluate(draft, (), at))
    current = observations["planned"]
    assert _verify(saved, current).verified
    member = next(p for p in current.principals if p.key == "sam")
    alias = Principal("alias", "user", "Other", "internal", "new", member.directory_key)
    partial = Snapshot(
        current.observed_at,
        current.items,
        (*current.principals, alias),
        current.grants,
        current.memberships,
    )
    report = _verify(saved, partial)
    assert report.policy.status == "passed"
    assert report.agreement == "inconclusive" and not report.verified
    assert not report.membership_changes
    assert any(g.reason == "ambiguous_identity" for g in report.gaps)


def test_evaluation_time_must_cover_the_observation_it_claims(
    lab, proposal, observations, at
):
    saved = _predict(lab, proposal, (Rule("public", "no_public"),), at)
    current = observations["planned"]
    assert current.observed_at > at
    early = evaluate(current, saved.subjects, at)
    policy = check_rules(current, early, proposal.root_key, saved.rules)
    report = verification_result(saved, current, early, policy)
    assert report.policy.status == "passed"
    assert report.agreement == "inconclusive" and not report.verified
    assert any(g.reason == "no_fresh_observation" for g in report.gaps)
