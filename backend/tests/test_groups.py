from dataclasses import replace

from app.engine.groups import membership_paths
from app.engine.types import Gap, Membership


def _index(lab):
    members = {}
    for edge in lab.memberships:
        members.setdefault(edge.group_key, []).append(edge)
    return {key: tuple(edges) for key, edges in members.items()}


def test_two_independent_branches_then_one_is_removed(lab):
    second = (
        Membership("alumni", "team", "group"),
        Membership("team", "class-2025", "group"),
    )
    both = replace(lab, memberships=lab.memberships + second)
    paths, gaps = membership_paths("alumni", "sam", _index(both))
    assert not gaps
    assert {tuple(edge.group_key for edge in chain) for chain in paths} == {
        ("class-2025", "alumni"),
        ("class-2025", "team", "alumni"),
    }

    remaining = replace(
        both,
        memberships=tuple(
            edge
            for edge in both.memberships
            if edge.group_key != "alumni" or edge.member_key == "team"
        ),
    )
    paths, gaps = membership_paths("alumni", "sam", _index(remaining))
    assert not gaps
    assert len(paths) == 1
    assert tuple(edge.group_key for edge in paths[0]) == (
        "class-2025",
        "team",
        "alumni",
    )


def test_blocked_edge_is_not_a_possible_membership(lab):
    blocked = replace(
        lab,
        memberships=tuple(
            replace(edge, status="blocked") if edge.member_key == "bea" else edge
            for edge in lab.memberships
        ),
    )
    assert membership_paths("team", "bea", _index(blocked)) == ((), ())
    paths, gaps = membership_paths("team", "arun", _index(blocked))
    assert paths == ((lab.memberships[0],),)
    assert not gaps


def test_cycle_stops_only_its_own_branch(lab):
    back_edge = Membership("class-2025", "alumni", "group")
    cyclic = replace(lab, memberships=(*lab.memberships, back_edge))
    paths, gaps = membership_paths("alumni", "sam", _index(cyclic))
    assert len(paths) == 1
    assert [edge.member_key for edge in paths[0]] == ["sam", "class-2025"]
    assert gaps == (Gap("group_cycle", group_key="alumni", subject_key="sam"),)


def test_hidden_branch_preserves_proof_and_stays_scoped(lab):
    unknown = Membership("class-2025", None, "unknown", status="hidden")
    mixed = replace(lab, memberships=(*lab.memberships, unknown))
    paths, gaps = membership_paths("alumni", "sam", _index(mixed))
    assert len(paths) == 1
    assert gaps == (Gap("hidden", group_key="class-2025", subject_key="sam"),)
    assert membership_paths("team", "sam", _index(mixed)) == ((), ())

    denied = Gap("directory_denied", group_key="class-2025")
    hidden = replace(
        lab,
        memberships=tuple(e for e in lab.memberships if e.group_key != "class-2025"),
    )
    assert membership_paths("alumni", "sam", _index(hidden), (denied,)) == (
        (),
        (denied,),
    )


def test_bounded_search_reports_incomplete_coverage(lab):
    paths, gaps = membership_paths("alumni", "sam", _index(lab), edge_limit=1)
    assert not paths
    assert gaps == (Gap("membership_limit", group_key="class-2025", subject_key="sam"),)
