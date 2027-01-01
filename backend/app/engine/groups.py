from collections.abc import Mapping

from app.engine.types import Gap, Membership, PrincipalKey

type Chain = tuple[Membership, ...]


def membership_paths(
    group_key: PrincipalKey,
    subject_key: PrincipalKey,
    members: Mapping[PrincipalKey, tuple[Membership, ...]],
    gaps: tuple[Gap, ...] = (),
    *,
    edge_limit: int = 500,
) -> tuple[tuple[Chain, ...], tuple[Gap, ...]]:
    """Return member-first chains and gaps on branches reachable from this group."""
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
            if gap.group_key == group and gap.subject_key in (None, subject_key)
        )
        for edge in members.get(group, ()):
            # Count visits, including revisits via distinct branches in a dense graph.
            visited_edges += 1
            if visited_edges > edge_limit:
                issues.append(
                    Gap("membership_limit", group_key=group, subject_key=subject_key)
                )
                return tuple(chains), tuple(dict.fromkeys(issues))
            if edge.status == "blocked":
                continue
            if (
                edge.status != "active"
                or edge.member_key is None
                or edge.member_kind == "unknown"
            ):
                reason = "unknown_member" if edge.status == "active" else edge.status
                issues.append(Gap(reason, group_key=group, subject_key=subject_key))
            elif edge.member_kind == "group":
                stack.append((edge.member_key, (edge, *chain)))
            elif edge.member_key == subject_key:
                chains.append((edge, *chain))

    return tuple(dict.fromkeys(chains)), tuple(dict.fromkeys(issues))
