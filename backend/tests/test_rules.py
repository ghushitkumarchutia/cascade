from dataclasses import replace

import pytest

from app.engine.evaluate import evaluate
from app.engine.rules import check_rules, find_conflicts
from app.engine.types import Gap, Grant, Membership, Principal, Role, Rule


def _check(snapshot, at, *requirements, subjects=("arun", "bea", "sam", "mina")):
    evaluated = evaluate(snapshot, subjects, at)
    return check_rules(snapshot, evaluated, "records", requirements)


def _extra(lab, person, *grants):
    return replace(
        lab, principals=(*lab.principals, person), grants=(*lab.grants, *grants)
    )


def test_external_nested_group_is_also_a_known_external_member(lab, at):
    nested = replace(
        lab,
        principals=tuple(
            replace(p, affiliation="external") if p.key == "class-2025" else p
            for p in lab.principals
        ),
    )
    result = _check(nested, at, Rule("staff", "no_external"))
    assert result.status == "failed"
    (external,) = result.findings
    assert external.subject_key == "class-2025"
    assert external.memberships[0].group_key == "alumni"


def test_proven_minimum_stands_with_a_hidden_branch(lab, at):
    denied = replace(lab, gaps=(Gap("hidden", group_key="alumni"),))
    result = _check(
        denied, at, Rule("confirmed", "minimum", "sam", threshold=Role.VIEWER)
    )
    assert not any(f.item_key == "notes" for f in result.findings)
    assert result.gaps


def test_group_limit_does_not_turn_a_published_group_path_into_source_access(lab, at):
    group = next(p for p in lab.principals if p.kind == "group" and p.key == "alumni")
    publication = Grant(
        "consent", group.key, group.permission_key, Role.VIEWER, view="published"
    )
    evidence = replace(lab, grants=(publication,))
    cap = Rule("bound", "maximum", group.key, threshold=Role.NONE)
    result = _check(evidence, at, cap)
    assert result.status == "passed"
    assert _check(evidence, at, Rule("removal", "lose", group.key)).status == "failed"


def test_an_unevaluated_rule_set_cannot_look_like_a_success(lab, at):
    assert _check(lab, at).outcomes == ()
    assert _check(lab, at).findings == ()


def test_six_predicates_and_empty_policy(lab, at):
    assert _check(lab, at).status == "unevaluated"
    result = _check(
        lab,
        at,
        Rule("editing", "retain", "bea"),
        Rule("remove", "lose", "sam"),
        Rule("minimum", "minimum", "arun", threshold=Role.CONTRIBUTOR),
        Rule("maximum", "maximum", "arun", threshold=Role.CONTRIBUTOR),
        Rule("private", "no_public"),
        Rule("internal", "no_external"),
    )
    assert dict(result.outcomes) == {
        "editing": "passed",
        "remove": "failed",
        "minimum": "passed",
        "maximum": "passed",
        "private": "passed",
        "internal": "passed",
    }
    assert result.status == "failed"
    (violation,) = result.findings
    assert (violation.rule.id, violation.subject_key, violation.item_key) == (
        "remove",
        "sam",
        "notes",
    )
    assert violation.source.item_key == "notes"
    assert violation.source.principal_key == "alumni"
    assert [m.group_key for m in violation.memberships] == ["class-2025", "alumni"]
    assert (
        violation.action and violation.lower_rank == violation.upper_rank == Role.VIEWER
    )


def test_scope_includes_the_root_but_omits_siblings(lab, at):
    result = _check(lab, at, Rule("sam", "lose", "sam", scope="root"))
    assert result.status == "passed"
    sibling = Principal("link", "anyone", "Anyone")
    example = _extra(lab, sibling, Grant("guide", "link", "public", Role.VIEWER))
    assert _check(example, at, Rule("private", "no_public")).status == "passed"
    assert (
        _check(lab, at, Rule("keep", "retain", "sam", scope="root")).status == "failed"
    )


@pytest.mark.parametrize("discoverable", (False, True))
def test_anyone_exposure_includes_links_without_a_known_visitor(lab, at, discoverable):
    link = Grant(
        "consent", "public", "open-link", Role.VIEWER, discoverable=discoverable
    )
    facts = _extra(lab, Principal("public", "anyone", "Anyone"), link)
    policy = _check(
        facts,
        at,
        Rule("anonymous", "no_public"),
        Rule("employees", "no_external"),
        subjects=(),
    )
    assert policy.status == "failed"
    assert all(f.source == link and f.item_key == "consent" for f in policy.findings)
    assert len(policy.findings) == 2


def test_publication_is_an_alternate_exposure_without_source_content(lab, at):
    copy = Grant(
        "consent", "public", "pub", Role.VIEWER, view="published", discoverable=False
    )
    facts = _extra(lab, Principal("public", "anyone", "Anyone"), copy)
    result = _check(
        facts,
        at,
        Rule("web", "no_public"),
        Rule("internal", "no_external"),
        Rule("lost", "lose", "sam"),
        Rule("cap", "maximum", "sam", threshold=Role.NONE),
    )
    assert dict(result.outcomes) == {
        "web": "failed",
        "internal": "failed",
        "lost": "failed",
        "cap": "failed",
    }
    finding = next(
        f for f in result.findings if f.rule.id == "lost" and f.item_key == "consent"
    )
    assert finding.source == copy and finding.reason == "published_copy"
    assert not any(
        f.rule.id == "cap" and f.item_key == "consent" for f in result.findings
    )
    assert (
        evaluate(facts, ("sam",), at).for_pair("sam", "consent").upper_rank == Role.NONE
    )


def test_external_domain_is_an_exposure_even_without_a_matching_person(lab, at):
    target = Principal(
        "guests", "domain", "Guests", "external", domain="partner.invalid"
    )
    domain = Grant("notes", "guests", "domain", Role.VIEWER, discoverable=False)
    facts = _extra(lab, target, domain)
    external, public = Rule("outside", "no_external"), Rule("public", "no_public")
    result = _check(facts, at, external, public)
    assert dict(result.outcomes) == {"outside": "failed", "public": "passed"}
    assert result.findings[0].source == domain
    unknown = _extra(lab, replace(target, affiliation="unknown"), domain)
    assert _check(unknown, at, external).status == "unresolved"


def test_external_member_is_a_failure_even_with_a_second_unreadable_branch(lab, at):
    outsider = replace(
        lab,
        principals=tuple(
            replace(p, affiliation="external") if p.key == "sam" else p
            for p in lab.principals
        ),
        gaps=(Gap("hidden", group_key="alumni"),),
    )
    verdict = _check(outsider, at, Rule("staff", "no_external"), subjects=())
    assert verdict.status == "failed"
    outside = next(f for f in verdict.findings if f.reason == "external_member")
    assert outside.subject_key == "sam"
    assert outside.source.item_key == "notes"
    assert len(outside.memberships) == 2 and outside.gaps
    assert (
        _check(
            replace(lab, gaps=outsider.gaps), at, Rule("staff", "no_external")
        ).status
        == "unresolved"
    )


def test_viewer_plus_possible_contributor_preserves_both_bounds(lab, at):
    hidden = replace(
        lab,
        memberships=tuple(e for e in lab.memberships if e.group_key != "team"),
        gaps=(Gap("denied", group_key="team"),),
    )
    floor = Rule("low", "minimum", "arun", threshold=Role.VIEWER)
    cap = Rule("high", "maximum", "arun", threshold=Role.VIEWER)
    result = _check(hidden, at, floor, cap)
    failures = [f for f in result.findings if f.item_key == "consent"]
    assert len(failures) == 1
    cap_issue = failures[0]
    assert cap_issue.rule == cap and cap_issue.status == "unresolved"
    assert (cap_issue.lower_rank, cap_issue.upper_rank) == (
        Role.VIEWER,
        Role.CONTRIBUTOR,
    )
    assert cap_issue.source.item_key == "department"
    assert cap_issue.gaps
    assert (
        _check(
            hidden, at, Rule("edit", "minimum", "arun", threshold=Role.CONTENT_MANAGER)
        ).status
        == "failed"
    )
    assert (
        _check(
            hidden, at, Rule("bound", "maximum", "arun", threshold=Role.CONTRIBUTOR)
        ).status
        == "passed"
    )


def test_strongest_overlapping_bounds_show_both_rule_ids_and_chain(lab):
    minimum = Rule("edit", "minimum", "alumni", threshold=Role.CONTRIBUTOR)
    cap = Rule("read", "maximum", "sam", "root", Role.VIEWER)
    weak = Rule("weak", "retain", "sam")
    (conflict,) = find_conflicts(lab, "records", (weak, cap, minimum))
    assert conflict.rule_ids == ("edit", "read")
    assert (conflict.item_key, conflict.subject_key) == ("records", "sam")
    assert (conflict.minimum, conflict.maximum) == (Role.CONTRIBUTOR, Role.VIEWER)
    assert [edge.group_key for edge in conflict.memberships] == ["class-2025", "alumni"]
    assert not find_conflicts(lab, "records", (weak, cap))
    assert not find_conflicts(
        lab, "records", (minimum, replace(cap, subject_key="arun"))
    )
    assert len(find_conflicts(lab, "records", (weak, Rule("out", "lose", "sam")))) == 3


def test_rule_ids_and_thresholds_cannot_be_ambiguous(lab):
    with pytest.raises(ValueError):
        find_conflicts(
            lab,
            "records",
            (Rule("same", "retain", "arun"), Rule("same", "lose", "arun")),
        )
    with pytest.raises(ValueError):
        Rule("invalid", "minimum", "arun")
    with pytest.raises(ValueError):
        Rule("broad", "no_external", "arun")


def test_group_denial_includes_its_own_grant_and_reachable_people(lab, at):
    deny = Rule("remove-group", "lose", "alumni")
    result = _check(lab, at, deny)
    assert result.status == "failed"
    assert {f.subject_key for f in result.findings} == {"alumni", "sam"}
    assert all(f.source.item_key == "notes" for f in result.findings)
    anonymous = replace(lab, memberships=())
    hidden = replace(anonymous, gaps=(Gap("hidden", group_key="alumni"),))
    for facts in (anonymous, hidden):
        assert _check(facts, at, deny).status == "failed"
        assert (
            _check(facts, at, Rule("edit", "retain", "alumni")).status == "unresolved"
        )
        assert _check(facts, at, replace(deny, scope="root")).status == "unresolved"


def test_missing_branch_prevents_universal_success_without_hiding_failure(
    lab, rules, at
):
    facts = replace(
        lab,
        items=tuple(
            replace(i, inspected=False) if i.key == "notes" else i for i in lab.items
        ),
    )
    verdict = _check(facts, at, *rules)
    assert verdict.status == "failed" and verdict.gaps
    assert dict(verdict.outcomes)["bea-edit"] == "unresolved"
    assert any(
        f.subject_key == "arun" and f.status == "failed" for f in verdict.findings
    )
    assert _check(facts, at, Rule("public", "no_public")).status == "unresolved"


def test_unknown_link_possession_prevents_content_removal_success(lab, at):
    audience = Principal("public", "anyone", "Anyone")
    link = Grant(
        "consent", "public", "link", Role.VIEWER, discoverable=False, requires_key=True
    )
    facts = _extra(lab, audience, link)
    policy = _check(facts, at, Rule("remove", "lose", "sam"))
    assert any(f.status == "unresolved" and f.source == link for f in policy.findings)


def test_inaccessible_subject_and_expansion_are_never_vacuously_successful(lab, at):
    missing = _check(lab, at, Rule("remove", "lose", "arun"), subjects=("mina",))
    assert missing.status == "unresolved"
    assert all(f.reason == "missing_access" for f in missing.findings)
    hidden = Membership("team", None, "unknown", "hidden")
    snapshot = replace(lab, memberships=(*lab.memberships, hidden))
    expanded = _check(snapshot, at, Rule("retained", "retain", "team"))
    assert expanded.status == "unresolved"
    assert any(f.reason == "incomplete_group" for f in expanded.findings)


def test_known_proof_beats_ambiguous_evidence_and_link_unresolved_does_not_hide_failure(
    lab, at
):
    public = Principal("public", "anyone", "Anyone")
    known = Grant("records", "public", "known", Role.VIEWER)
    uncertain = Grant("notes", "public", "uncertain", Role.VIEWER, evidence="uncertain")
    outcome = _check(
        _extra(lab, public, known, uncertain), at, Rule("wide", "no_public")
    )
    assert outcome.status == "failed"
    assert {f.status for f in outcome.findings} == {"failed", "unresolved"}


def test_domain_membership_does_not_turn_a_private_publication_into_a_public_one(
    lab, at
):
    domain = Principal(
        "limited", "domain", "Internal", "internal", domain="lab.invalid"
    )
    content = Grant(
        "notes", "limited", "domain-publication", Role.VIEWER, view="published"
    )
    example = _extra(lab, domain, content)
    result = _check(
        example,
        at,
        Rule("web", "no_public"),
        Rule("outside", "no_external"),
        Rule("claim", "lose", "arun", scope="root"),
    )
    assert dict(result.outcomes)["web"] == "passed"
    assert dict(result.outcomes)["outside"] == "passed"
    assert not any(f.item_key == "notes" for f in result.findings)


def test_ambiguous_external_user_grant_remains_uncertain(lab, at):
    personal = replace(
        lab,
        principals=tuple(
            replace(p, affiliation="external") if p.key == "arun" else p
            for p in lab.principals
        ),
        memberships=tuple(m for m in lab.memberships if m.member_key != "arun"),
    )
    ambiguous = replace(
        personal,
        grants=tuple(
            replace(g, permission_key="other") if g.principal_key == "arun" else g
            for g in personal.grants
        ),
    )
    assert _check(ambiguous, at, Rule("staff", "no_external")).status == "unresolved"


def test_strict_group_checks_apply_to_each_observed_member(lab, at):
    group = Rule("editors", "minimum", "team", threshold=Role.CONTRIBUTOR)
    assert _check(lab, at, group).status == "passed"
    extra = Membership("team", "sam", "user")
    changed = replace(lab, memberships=(*lab.memberships, extra))
    report = _check(changed, at, group)
    assert report.status == "passed"
    partial = _check(changed, at, group, subjects=("arun", "bea"))
    assert partial.status == "unresolved" and all(
        f.memberships == (extra,) for f in partial.findings
    )


def test_direct_group_cap_applies_even_when_all_known_members_are_hidden(lab, at):
    unobserved = replace(
        lab, memberships=(), gaps=(Gap("directory_denied", group_key="team"),)
    )
    issue = _check(
        unobserved, at, Rule("cap", "maximum", "team", threshold=Role.VIEWER)
    )
    assert issue.status == "failed"
    assert any(
        f.source.item_key == "department"
        for f in issue.findings
        if f.status == "failed"
    )
