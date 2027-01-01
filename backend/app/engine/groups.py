from collections import defaultdict
from collections.abc import Mapping

from app.engine.types import (
    Gap,
    Membership,
    Principal,
    PrincipalKey,
    Snapshot,
    visible_memberships,
)

type Chain = tuple[Membership, ...]


def membership_index(
    snapshot: Snapshot, people: dict[PrincipalKey, Principal]
) -> tuple[dict[PrincipalKey, tuple[Membership, ...]], tuple[Gap, ...]]:
    def identified(key: PrincipalKey | None, kind: str) -> bool:
        person = people.get(key)
        return person is not None and person.kind == kind and bool(person.directory_key)

    members = defaultdict(list)
    gaps = [gap for gap in snapshot.gaps if gap.group_key is not None]
    edges = sorted(
        set(snapshot.memberships),
        key=lambda e: (e.group_key, e.member_kind, e.member_key or "", e.status),
    )
    for person in people.values():
        if person.kind == "group" and not identified(person.key, "group"):
            gaps.append(Gap("ambiguous_identity", group_key=person.key))
    for edge in edges:
        if edge.status == "active" and not (
            identified(edge.group_key, "group")
            and identified(edge.member_key, edge.member_kind)
        ):
            gaps.append(Gap("ambiguous_identity", group_key=edge.group_key))
            continue
        members[edge.group_key].append(edge)
    return {key: tuple(edges) for key, edges in members.items()}, tuple(gaps)


def membership_paths(
    group_key: PrincipalKey,
    subject_key: PrincipalKey | None,
    members: Mapping[PrincipalKey, tuple[Membership, ...]],
    gaps: tuple[Gap, ...] = (),
    *,
    edge_limit: int = 500,
) -> tuple[tuple[Chain, ...], tuple[Gap, ...]]:
    """Resolve one person, or the entire visible roster when the subject is None."""
    chains: list[Chain] = []
    issues: list[Gap] = []
    stack: list[tuple[PrincipalKey, Chain]] = [(group_key, ())]
    visited_edges = 0

    while stack:
        group, chain = stack.pop()
        if any(edge.group_key == group for edge in chain):
            issues.append(Gap("group_cycle", group_key=group, subject_key=subject_key))
            continue
        issues.extend(
            gap
            for gap in gaps
            if gap.group_key == group
            and (subject_key is None or gap.subject_key in (None, subject_key))
        )
        for edge in visible_memberships(members.get(group, ())):
            # Count visits, including revisits via distinct branches in a dense graph.
            visited_edges += 1
            if visited_edges > edge_limit:
                issues.append(
                    Gap("membership_limit", group_key=group, subject_key=subject_key)
                )
                return tuple(chains), tuple(dict.fromkeys(issues))
            if (
                edge.status != "active"
                or edge.member_key is None
                or edge.member_kind == "unknown"
            ):
                reason = "unknown_member" if edge.status == "active" else edge.status
                issues.append(Gap(reason, group_key=group, subject_key=subject_key))
            elif edge.member_kind == "group":
                if subject_key is None:
                    chains.append((edge, *chain))
                stack.append((edge.member_key, (edge, *chain)))
            elif subject_key is None or edge.member_key == subject_key:
                chains.append((edge, *chain))

    return tuple(dict.fromkeys(chains)), tuple(dict.fromkeys(issues))
