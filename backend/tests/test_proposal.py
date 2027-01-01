from dataclasses import FrozenInstanceError, replace

import pytest

from app.engine.evaluate import evaluate
from app.engine.proposal import apply_proposal
from app.engine.types import Grant, GrantChange, Principal, Proposal, Role


def test_empty_overlay_preserves_every_fact_and_can_reset(lab, proposal, at):
    before = evaluate(lab, ("bea", "arun"), at)
    empty = Proposal("records")
    assert apply_proposal(lab, empty) == lab
    proposed = apply_proposal(lab, proposal)
    assert apply_proposal(proposed, empty) == proposed
    assert proposed.memberships is lab.memberships
    assert proposed.principals is lab.principals
    assert proposed.observed_at == lab.observed_at
    assert {i.key for i in proposed.items if i.limited} == {"records"}
    assert all(g in proposed.grants for g in lab.grants)
    assert not any(i.limited for i in lab.items)
    assert not any(g.principal_key == "bea" for g in lab.grants)
    assert evaluate(lab, ("bea", "arun"), at) == before
    with pytest.raises(FrozenInstanceError):
        proposed.items[0].limited = True


def test_only_root_grant_changes_and_child_sources_survive(lab, proposal, at):
    after = apply_proposal(lab, proposal)
    access = evaluate(after, ("arun", "bea", "sam"), at)
    assert access.for_pair("arun", "consent").lower_rank == Role.VIEWER
    assert access.for_pair("sam", "notes").lower_rank == Role.VIEWER
    for key in ("records", "consent", "notes"):
        row = access.for_pair("bea", key)
        assert row.lower_rank == Role.CONTRIBUTOR
        assert row.paths[0].grant.item_key == "records"
    assert access.for_pair("bea", "guide").paths[0].grant.item_key == "department"


def test_edit_existing_detail_and_remove_by_permission_id(lab, proposal, at):
    granted = apply_proposal(lab, proposal)
    direct = next(g for g in granted.grants if g.principal_key == "bea")
    original = replace(direct, role=Role.CONTENT_MANAGER, detail_role=Role.CONTRIBUTOR)
    facts = replace(granted, grants=(*lab.grants, original))
    edit = GrantChange("change", "bea", Role.VIEWER)
    changed = apply_proposal(facts, Proposal("records", changes=(edit,)))
    assert (
        evaluate(changed, ("bea",), at).for_pair("bea", "notes").lower_rank
        == Role.VIEWER
    )
    assert any(
        g.effective_role == Role.CONTRIBUTOR and g == original for g in facts.grants
    )
    remove = GrantChange("remove", permission_key=direct.permission_key)
    reset = apply_proposal(changed, Proposal("records", changes=(remove,)))
    assert reset.grants == lab.grants
    assert (
        evaluate(reset, ("bea",), at).for_pair("bea", "notes").upper_rank == Role.NONE
    )


def test_add_an_identified_group_and_keep_its_membership_path(lab, at):
    change = GrantChange("add", "alumni", Role.VIEWER)
    result = apply_proposal(lab, Proposal("records", True, (change,)))
    paths = evaluate(result, ("sam",), at).for_pair("sam", "notes").paths
    assert {path.grant.item_key for path in paths} == {"records", "notes"}
    assert all(len(path.memberships) == 2 for path in paths)


@pytest.mark.parametrize(
    "change",
    [
        GrantChange("add", "new@example.invalid", Role.VIEWER),
        GrantChange("add", "class-2025", Role.VIEWER),
        GrantChange("add", "bea", Role.NONE),
        GrantChange("add", "bea", Role.MANAGER),
        GrantChange("add", "bea", 99),
        GrantChange("add", "bea", Role.VIEWER, item_key="notes"),
        GrantChange("change", "team", Role.VIEWER),
        GrantChange("remove", permission_key="perm-201"),
        GrantChange("remove", "arun", item_key="consent"),
        GrantChange("remove", "mina"),
        GrantChange("remove", "bea", Role.VIEWER),
        GrantChange("change_membership", "team", Role.VIEWER),
    ],
)
def test_reject_edits_outside_the_model(lab, change):
    with pytest.raises(ValueError):
        apply_proposal(lab, Proposal("records", True, (change,)))


def test_reject_unknown_roots_addresses_audiences_and_duplicate_edits(lab, proposal):
    for root in ("missing", "consent", "department", "lab"):
        with pytest.raises(ValueError):
            apply_proposal(lab, Proposal(root, True))
    public = Principal("web", "anyone", "Public", permission_key="web-id")
    facts = replace(lab, principals=(*lab.principals, public))
    for changes in [
        proposal.changes * 2,
        (GrantChange("add", "web", Role.VIEWER),),
        (GrantChange("add", "bea", Role.VIEWER, permission_key="perm-202"),),
    ]:
        with pytest.raises(ValueError):
            apply_proposal(facts, replace(proposal, changes=changes))
    edited = apply_proposal(lab, proposal)
    with pytest.raises(ValueError):
        apply_proposal(edited, proposal)
    with pytest.raises(ValueError):
        apply_proposal(
            edited,
            replace(
                proposal,
                changes=(
                    GrantChange("change", "bea", Role.VIEWER),
                    GrantChange("remove", permission_key="perm-103"),
                ),
            ),
        )


def test_expiry_is_preserved_and_evaluated_at_the_requested_time(lab, proposal, at):
    limited = apply_proposal(lab, proposal)
    expired = replace(
        limited,
        grants=tuple(
            replace(g, expiry=at) if g.principal_key == "bea" else g
            for g in limited.grants
        ),
    )
    role_edit = GrantChange("change", "bea", Role.VIEWER)
    draft = apply_proposal(expired, Proposal("records", changes=(role_edit,)))
    assert (
        evaluate(draft, ("bea",), at.replace(hour=9))
        .for_pair("bea", "notes")
        .lower_rank
        == Role.VIEWER
    )
    assert (
        evaluate(draft, ("bea",), at).for_pair("bea", "notes").upper_rank == Role.NONE
    )


def test_equivalent_grant_facts_are_order_independent(lab, proposal, at):
    keys = ("arun", "sam", "bea")
    repeated = replace(lab, grants=tuple(reversed(lab.grants)) * 2)
    result = evaluate(apply_proposal(lab, proposal), keys, at)
    assert evaluate(apply_proposal(repeated, proposal), keys, at) == result
    direct = Grant("records", "bea", "perm-103", Role.CONTRIBUTOR)
    duplicated = replace(lab, grants=(*lab.grants, direct, direct))
    removal = Proposal("records", changes=(GrantChange("remove", "bea"),))
    assert apply_proposal(duplicated, removal) == lab


@pytest.mark.parametrize(
    "alter",
    [
        {"inherited": None},
        {"source_kind": "drive"},
        {"origin_key": "department"},
        {"deleted": True},
        {"evidence": "uncertain"},
        {"view": "metadata"},
        {"role": Role.MANAGER},
    ],
)
def test_uncertain_or_special_rows_cannot_be_overwritten(lab, alter):
    origin = Grant("records", "bea", "perm-103", Role.CONTRIBUTOR)
    facts = replace(lab, grants=(*lab.grants, replace(origin, **alter)))
    with pytest.raises(ValueError):
        apply_proposal(
            facts, Proposal("records", changes=(GrantChange("remove", "bea"),))
        )


def test_adding_direct_access_does_not_collide_with_inherited_detail(lab, at):
    on_root = next(g for g in lab.grants if g.item_key == "records")
    direct = GrantChange("add", on_root.principal_key, Role.VIEWER)
    edited = apply_proposal(lab, Proposal("records", True, (direct,)))
    identities = [(g.item_key, g.permission_key, g.detail_index) for g in edited.grants]
    assert len(identities) == len(set(identities))
    assert (
        evaluate(edited, ("bea",), at).for_pair("bea", "notes").lower_rank
        == Role.VIEWER
    )


def test_root_grants_cannot_be_referenced_by_an_inconsistent_identity(lab):
    group = next(p for p in lab.principals if p.key == "alumni")
    for principal in (
        replace(group, key="duplicate"),
        replace(group, key="copy", permission_key="other"),
    ):
        facts = replace(lab, principals=(*lab.principals, principal))
        with pytest.raises(ValueError):
            apply_proposal(
                facts,
                Proposal(
                    "records", changes=(GrantChange("add", "alumni", Role.VIEWER),)
                ),
            )


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (GrantChange("remove", "bea"), Role.NONE),
        (GrantChange("change", "bea", Role.VIEWER), Role.VIEWER),
    ],
)
def test_root_edit_reconciles_old_child_details_without_editing_them(
    lab, at, change, expected
):
    direct = Grant("records", "bea", "perm-103", Role.CONTRIBUTOR)
    detail = replace(direct, item_key="consent", inherited=True, origin_key="records")
    facts = replace(lab, grants=(direct, detail))
    draft = apply_proposal(facts, Proposal("records", changes=(change,)))
    assert facts.grants == (direct, detail) and detail in draft.grants
    replay = evaluate(draft, ("bea",), at)
    for key in ("records", "consent", "notes"):
        row = replay.for_pair("bea", key)
        assert row.lower_rank == row.upper_rank == expected
        assert not row.gaps


def test_add_rejects_an_id_already_bound_to_a_different_root_grant(lab, proposal):
    existing = Grant("records", "sam", "perm-103", Role.VIEWER)
    facts = replace(lab, grants=(*lab.grants, existing))
    with pytest.raises(ValueError):
        apply_proposal(facts, proposal)
