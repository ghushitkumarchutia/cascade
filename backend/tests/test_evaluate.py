import ast
from dataclasses import replace
from pathlib import Path

from app.engine.evaluate import evaluate
from app.engine.types import Gap, Grant, Item, Membership, Principal, Role


def _limit(lab, *folders):
    return replace(
        lab,
        items=tuple(
            replace(item, limited=True) if item.key in folders else item
            for item in lab.items
        ),
    )


def test_inherited_grant_stops_at_the_selected_folder(lab, at):
    before = evaluate(lab, ("bea",), at)
    after = evaluate(_limit(lab, "records"), ("bea",), at)
    assert {row.item_key for row in before.access} == {
        "records",
        "consent",
        "notes",
        "training",
        "guide",
    }
    for key in ("records", "consent", "notes"):
        original = before.for_pair("bea", key)
        assert original.lower_rank == original.upper_rank == Role.CONTRIBUTOR
        assert len(original.paths) == 1
        restricted = after.for_pair("bea", key)
        assert restricted.lower_rank == restricted.upper_rank == Role.NONE
        assert not restricted.paths
        assert len(restricted.blocked_paths) == 1
        path = restricted.blocked_paths[0]
        assert path.grant.item_key == "department"
        assert path.blocked_at == "records"
        assert [edge.member_key for edge in path.memberships] == ["bea"]
    assert after.for_pair("bea", "records").metadata is None
    assert after.for_pair("bea", "guide").lower_rank == Role.CONTRIBUTOR
    assert not after.gaps


def test_folder_metadata_has_no_content_rank_and_stops_at_the_folder(lab, at):
    reader = Grant("records", "bea", "perm-103", Role.VIEWER, view="metadata")
    limited = _limit(lab, "records")
    visible = replace(limited, grants=(*limited.grants, reader))
    result = evaluate(visible, ("bea", "sam"), at)
    folder = result.for_pair("bea", "records")
    assert folder.metadata is True
    assert folder.lower_rank == folder.upper_rank == Role.NONE
    assert folder.state == "metadata_only"
    assert result.for_pair("sam", "records").metadata is False
    for key in ("consent", "notes"):
        child = result.for_pair("bea", key)
        assert child.state == "none"
        assert not child.paths
        assert child.metadata is False


def test_direct_child_viewer_survives_the_loss_of_inherited_editing(lab, at):
    before = evaluate(lab, ("arun",), at)
    after = evaluate(_limit(lab, "records"), ("arun",), at)
    original = before.for_pair("arun", "consent")
    assert original.lower_rank == original.upper_rank == Role.CONTRIBUTOR
    assert {(p.grant.item_key, p.grant.effective_role) for p in original.paths} == {
        ("department", Role.CONTRIBUTOR),
        ("consent", Role.VIEWER),
    }
    retained = after.for_pair("arun", "consent")
    assert retained.lower_rank == retained.upper_rank == Role.VIEWER
    assert len(retained.paths) == 1
    assert retained.paths[0].grant.item_key == "consent"
    assert retained.paths[0].memberships == ()
    assert retained.blocked_paths[0].grant.principal_key == "team"
    assert after.for_pair("arun", "notes").upper_rank == Role.NONE
    assert not after.gaps
    assert lab.items == tuple(replace(i, limited=False) for i in lab.items)
    assert evaluate(lab, ("arun",), at) == before


def test_direct_group_path_starts_again_on_a_child(lab, at):
    result = evaluate(_limit(lab, "records"), ("sam",), at)
    assert result.for_pair("sam", "records").state == "none"
    row = result.for_pair("sam", "notes")
    assert row.lower_rank == row.upper_rank == Role.VIEWER
    assert len(row.paths) == 1
    path = row.paths[0]
    assert path.grant.item_key == "notes"
    assert [(e.member_key, e.group_key) for e in path.memberships] == [
        ("sam", "class-2025"),
        ("class-2025", "alumni"),
    ]


def test_only_drive_manager_survives_every_boundary(lab, at):
    content_manager = Grant("lab", "bea", "perm-103", Role.CONTENT_MANAGER, "drive")
    local = Grant("records", "arun", "perm-102", Role.CONTRIBUTOR)
    archive = Item("archive", "lab", "records", "folder", "Archive")
    nested = replace(
        lab,
        items=(
            archive,
            *(
                replace(i, parent_key="archive") if i.key == "consent" else i
                for i in reversed(lab.items)
            ),
        ),
        grants=(*lab.grants, content_manager, local),
    )
    active = evaluate(_limit(nested, "records"), ("mina", "bea", "arun"), at)
    assert active.for_pair("arun", "consent").lower_rank == Role.CONTRIBUTOR
    assert active.for_pair("bea", "records").upper_rank == Role.NONE
    assert {
        p.grant.effective_role for p in active.for_pair("bea", "records").blocked_paths
    } == {Role.CONTENT_MANAGER, Role.CONTRIBUTOR}

    result = evaluate(_limit(nested, "records", "archive"), ("mina", "bea", "arun"), at)
    for key in ("records", "archive", "consent"):
        manager = result.for_pair("mina", key)
        assert manager.lower_rank == manager.upper_rank == Role.MANAGER
        assert not manager.blocked_paths
        assert manager.paths[0].grant.source_kind == "drive"
    assert result.for_pair("arun", "archive").upper_rank == Role.NONE
    assert result.for_pair("arun", "consent").lower_rank == Role.VIEWER
    assert {
        (p.grant.item_key, p.blocked_at)
        for p in result.for_pair("arun", "consent").blocked_paths
    } == {("department", "records"), ("records", "archive")}
    assert not result.gaps


def test_group_role_cannot_create_a_management_exception(lab, at):
    item_manager = Grant("department", "bea", "perm-103", Role.MANAGER)
    original = replace(lab, grants=(*lab.grants, item_manager))
    limited = evaluate(_limit(original, "records"), ("bea",), at)
    assert limited.for_pair("bea", "consent").upper_rank == Role.NONE
    assert limited.for_pair("bea", "guide").lower_rank == Role.MANAGER


def test_independent_group_witnesses_and_scoped_uncertainty(lab, at):
    extra = Membership("alumni", "sam", "user")
    both = replace(lab, memberships=(*lab.memberships, extra))
    assert len(evaluate(both, ("sam",), at).for_pair("sam", "notes").paths) == 2
    assert len(evaluate(lab, ("sam",), at).for_pair("sam", "notes").paths) == 1
    missing = replace(
        lab,
        memberships=tuple(m for m in lab.memberships if m.group_key != "class-2025"),
        gaps=(Gap("hidden", group_key="class-2025"),),
    )
    result = evaluate(missing, ("sam", "mina"), at)
    uncertain = result.for_pair("sam", "notes")
    assert (uncertain.lower_rank, uncertain.upper_rank) == (Role.NONE, Role.VIEWER)
    assert uncertain.state == "unresolved"
    assert uncertain.gaps == missing.gaps
    assert not result.for_pair("sam", "consent").gaps
    assert result.for_pair("mina", "notes").lower_rank == Role.MANAGER
    assert result.for_pair("mina", "notes").gaps


def test_unknown_group_raises_only_the_upper_bound(lab, at):
    missing = replace(
        lab,
        memberships=tuple(e for e in lab.memberships if e.group_key != "team"),
        gaps=(Gap("directory_denied", group_key="team"),),
    )
    access = evaluate(missing, ("arun",), at).for_pair("arun", "consent")
    assert (access.lower_rank, access.upper_rank) == (Role.VIEWER, Role.CONTRIBUTOR)
    assert access.gaps == missing.gaps
    restricted = evaluate(_limit(missing, "records"), ("arun",), at)
    row = restricted.for_pair("arun", "consent")
    assert row.lower_rank == row.upper_rank == Role.VIEWER
    assert row.blocked_paths[0].gaps == missing.gaps


def test_expiry_uses_the_supplied_instant(lab, at):
    viewer = next(g for g in lab.grants if g.principal_key == "arun")
    expires = replace(
        lab,
        grants=tuple(replace(g, expiry=at) if g == viewer else g for g in lab.grants),
    )
    limited = _limit(expires, "records")
    earlier = evaluate(limited, ("arun",), at.replace(hour=9))
    assert earlier.for_pair("arun", "consent").lower_rank == Role.VIEWER
    assert (
        evaluate(limited, ("arun",), at).for_pair("arun", "consent").upper_rank
        == Role.NONE
    )


def test_individual_and_audience_evidence_are_separate(lab, at):
    audience = Principal("public", "anyone", "Anyone")
    link = Grant("notes", "public", "link-id", Role.VIEWER, discoverable=False)
    published = Grant("consent", "public", "publication", Role.VIEWER, view="published")
    facts = replace(
        lab,
        principals=(*lab.principals, audience),
        grants=(*lab.grants, link, published),
    )
    limited = _limit(facts, "records")
    result = evaluate(limited, ("bea",), at)
    possible = result.for_pair("bea", "notes")
    assert (possible.lower_rank, possible.upper_rank) == (Role.NONE, Role.VIEWER)
    assert possible.gaps
    assert result.for_pair("bea", "consent").upper_rank == Role.NONE
    assert ("consent", published) in result.exposures
    assert ("notes", link) in evaluate(limited, (), at).exposures


def test_missing_parent_unknown_role_and_inspection_remain_visible(lab, at):
    orphan = Item("orphan", "lab", "unknown", "folder", "Detached")
    unseen = Item("hidden", "lab", "records", "folder", "Hidden", inspected=False)
    unknown = Grant("guide", "bea", "perm-103", None)
    partial = replace(
        lab, items=(*lab.items, unseen, orphan), grants=(*lab.grants, unknown)
    )
    result = evaluate(partial, ("bea", "sam"), at)
    for key in ("hidden", "orphan"):
        row = result.for_pair("sam", key)
        assert (row.lower_rank, row.upper_rank) == (Role.NONE, Role.MANAGER)
        assert row.gaps and row.state == "unresolved"
    row = result.for_pair("bea", "guide")
    assert row.lower_rank == Role.CONTRIBUTOR
    assert row.upper_rank == Role.MANAGER
    assert row.gaps
    assert not result.for_pair("sam", "guide").gaps


def test_drive_identity_is_independent_of_directory_labels_and_aliases(lab, at):
    arun = next(p for p in lab.principals if p.key == "arun")
    bea = next(p for p in lab.principals if p.key == "bea")
    collision = replace(bea, label=arun.label, directory_key=arun.permission_key)
    snapshot = replace(
        lab, principals=tuple(collision if p == bea else p for p in lab.principals)
    )
    observed = evaluate(_limit(snapshot, "records"), ("bea",), at)
    assert observed.for_pair("bea", "consent").state == "none"

    alias = replace(bea, key="unresolved", directory_key=arun.directory_key)
    ambiguous = replace(lab, principals=(*lab.principals, alias))
    result = evaluate(ambiguous, ("arun",), at).for_pair("arun", "consent")
    assert (result.lower_rank, result.upper_rank) == (Role.VIEWER, Role.CONTRIBUTOR)
    assert result.gaps


def test_unknown_boundary_can_only_weaken_inherited_proof(lab, at):
    partial = replace(
        lab,
        items=tuple(
            replace(i, limited=None) if i.key == "records" else i for i in lab.items
        ),
    )
    review = evaluate(partial, ("arun", "mina", "sam"), at)
    path = review.for_pair("arun", "consent")
    assert (path.lower_rank, path.upper_rank) == (Role.VIEWER, Role.CONTRIBUTOR)
    assert path.gaps
    assert review.for_pair("mina", "consent").lower_rank == Role.MANAGER
    assert not review.for_pair("sam", "notes").gaps


def test_parent_from_another_drive_is_not_an_access_path(lab, at):
    detached = Item("z-other", "other", "department", "folder", "Other drive")
    facts = replace(lab, items=(*lab.items, detached))
    row = evaluate(facts, ("mina",), at).for_pair("mina", "z-other")
    assert (row.lower_rank, row.upper_rank) == (Role.NONE, Role.MANAGER)
    assert not row.paths
    assert row.gaps == (Gap("missing_parent", "z-other"),)


def test_inherited_only_row_is_a_gap_not_a_direct_grant(lab, at):
    direct = next(g for g in lab.grants if g.item_key == "consent" and not g.inherited)
    unknown = replace(direct, inherited=True, origin_key=None)
    facts = replace(
        lab, grants=tuple(unknown if g == direct else g for g in lab.grants)
    )
    result = evaluate(_limit(facts, "records"), ("arun", "bea"), at)
    access = result.for_pair("arun", "consent")
    assert not access.paths
    assert (access.lower_rank, access.upper_rank) == (Role.NONE, Role.VIEWER)
    assert access.gaps
    assert not result.for_pair("bea", "consent").gaps
    assert not result.for_pair("arun", "notes").gaps


def test_unclear_drive_role_never_proves_removal_or_a_manager_exception(lab, at):
    facts = replace(
        lab,
        grants=tuple(
            replace(g, role=None) if g.principal_key == "mina" else g
            for g in lab.grants
        ),
    )
    result = evaluate(_limit(facts, "records"), ("mina", "bea"), at)
    possible = result.for_pair("mina", "consent")
    assert (possible.lower_rank, possible.upper_rank) == (Role.NONE, Role.MANAGER)
    assert possible.gaps
    assert result.for_pair("bea", "consent").state == "none"


def test_explicit_detail_beats_the_combined_permission_role(lab, at):
    facts = replace(
        lab,
        grants=tuple(
            replace(g, role=Role.MANAGER, detail_role=Role.VIEWER)
            if g.principal_key == "arun"
            else g
            for g in lab.grants
        ),
    )
    result = evaluate(_limit(facts, "records"), ("arun",), at)
    access = result.for_pair("arun", "consent")
    assert access.lower_rank == access.upper_rank == Role.VIEWER


def test_replay_is_independent_of_provider_row_order(lab, at):
    reordered = replace(
        lab,
        principals=tuple(reversed(lab.principals)),
        items=tuple(reversed(lab.items)),
        grants=tuple(reversed(lab.grants)),
        memberships=tuple(reversed(lab.memberships)),
    )
    assert evaluate(reordered, ("bea", "arun"), at) == evaluate(
        lab, ("arun", "bea"), at
    )


def test_expired_origin_cannot_be_revived_by_a_descendant_row(lab, at):
    expired = replace(
        lab,
        grants=tuple(
            replace(g, expiry=at) if g.item_key == "department" else g
            for g in lab.grants
        ),
    )
    result = evaluate(expired, ("bea",), at)
    assert all(row.state == "none" for row in result.access)
    assert not result.gaps


def test_unknown_person_with_no_grants_has_no_proof_of_removal(lab, at):
    empty = replace(lab, grants=())
    result = evaluate(empty, ("bea", "unidentified"), at)
    unknown = result.for_pair("unidentified", "consent")
    assert unknown.state == "unresolved"
    assert (unknown.lower_rank, unknown.upper_rank) == (Role.NONE, Role.MANAGER)
    assert unknown.gaps
    assert result.for_pair("bea", "consent").state == "none"


def test_unobserved_member_with_one_valid_branch_retains_the_confirmed_rank(lab, at):
    uncertain = Membership("alumni", None, "unknown", status="hidden")
    facts = replace(lab, memberships=(*lab.memberships, uncertain))
    row = evaluate(_limit(facts, "records"), ("sam",), at).for_pair("sam", "notes")
    assert row.lower_rank == row.upper_rank == Role.VIEWER
    assert row.gaps
    assert any(not p.gaps and len(p.memberships) == 2 for p in row.paths)


def test_unreliable_user_evidence_does_not_confirm_access(lab, at):
    file_grant = next(g for g in lab.grants if g.principal_key == "arun")
    for change in (
        {"deleted": True},
        {"evidence": "uncertain"},
        {"permission_key": "alias"},
    ):
        facts = replace(
            lab,
            grants=tuple(
                replace(g, **change) if g == file_grant else g for g in lab.grants
            ),
        )
        result = evaluate(_limit(facts, "records"), ("arun",), at)
        row = result.for_pair("arun", "consent")
        assert (row.lower_rank, row.upper_rank) == (Role.NONE, Role.VIEWER)
        assert row.gaps and row.state == "unresolved"


def test_cycle_in_parent_facts_does_not_invent_a_drive_connection(lab, at):
    loop = (
        Item("a", "lab", "b", "folder", "First"),
        Item("b", "lab", "a", "folder", "Second"),
    )
    facts = replace(lab, items=(*lab.items, *loop))
    result = evaluate(facts, ("mina",), at)
    for key in ("a", "b"):
        row = result.for_pair("mina", key)
        assert (row.lower_rank, row.upper_rank) == (Role.NONE, Role.MANAGER)
        assert row.gaps[0].reason == "parent_cycle"
    assert not result.for_pair("mina", "consent").gaps


def test_engine_import_boundary():
    app = Path(__file__).parents[1] / "app"
    allowed = {
        "types": {"dataclasses", "datetime", "enum", "typing"},
        "groups": {"app.engine.types", "collections", "collections.abc"},
        "evaluate": {
            "app.engine.types",
            "app.engine.groups",
            "collections",
            "datetime",
        },
        "proposal": {"app.engine.types", "dataclasses"},
        "rules": {"app.engine.types", "app.engine.groups", "collections"},
        "compare": {"app.engine.types", "collections"},
        "__init__": set(),
    }
    for file in (app / "__init__.py", *(app / "engine").glob("*.py")):
        tree = ast.parse(file.read_text(), filename=str(file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                assert all(alias.name in allowed[file.stem] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                assert not node.level and node.module in allowed[file.stem]
            elif isinstance(node, ast.Call):
                assert getattr(node.func, "id", None) not in {"open", "__import__"}
                assert getattr(node.func, "attr", None) not in {
                    "now",
                    "today",
                    "utcnow",
                }


def test_conflicting_identity_is_unresolved_in_either_order(lab, at):
    person = next(p for p in lab.principals if p.key == "arun")
    alias = replace(person, permission_key="other")
    for people in ((*lab.principals, alias), (alias, *lab.principals)):
        facts = replace(lab, principals=people)
        result = evaluate(facts, ("arun",), at).for_pair("arun", "consent")
        assert result.gaps and result.lower_rank == Role.NONE
        assert result.upper_rank >= Role.VIEWER


def test_contradictory_roles_for_one_detail_are_not_independent_grants(lab, at):
    direct = next(g for g in lab.grants if g.principal_key == "arun")
    edit = replace(direct, role=Role.CONTRIBUTOR)
    facts = replace(lab, grants=(direct, edit))
    result = evaluate(facts, ("arun",), at)
    assert result == evaluate(replace(facts, grants=(edit, direct)), ("arun",), at)
    row = result.for_pair("arun", "consent")
    assert (row.lower_rank, row.upper_rank) == (Role.NONE, Role.CONTRIBUTOR)
    assert {g.reason for g in row.gaps} == {"conflicting_detail"}

    separate = replace(edit, detail_index=1)
    facts = replace(lab, grants=(direct, separate))
    row = evaluate(facts, ("arun",), at).for_pair("arun", "consent")
    assert row.lower_rank == Role.CONTRIBUTOR and len(row.paths) == 2
