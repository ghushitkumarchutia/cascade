from collections import Counter, abc, defaultdict, deque
from datetime import datetime

from app.engine.groups import membership_paths
from app.engine.types import (
    Access,
    Evaluation,
    Gap,
    Grant,
    Item,
    ItemKey,
    Membership,
    Path,
    Principal,
    PrincipalKey,
    Role,
    Snapshot,
    require_utc,
)

type _Resolved = dict[tuple[Grant, PrincipalKey], tuple[Path, ...]]


def _group_index(
    snapshot: Snapshot, people: dict[PrincipalKey, Principal]
) -> tuple[dict[PrincipalKey, tuple[Membership, ...]], tuple[Gap, ...]]:
    directory_ids = Counter(p.directory_key for p in people.values() if p.directory_key)

    def identified(key: PrincipalKey | None, kind: str) -> bool:
        person = people.get(key)
        return (
            person is not None
            and person.kind == kind
            and directory_ids[person.directory_key] == 1
        )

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
        if edge.status == "blocked":
            continue
        if edge.status == "active" and not (
            identified(edge.group_key, "group")
            and identified(edge.member_key, edge.member_kind)
        ):
            gaps.append(Gap("ambiguous_identity", group_key=edge.group_key))
            continue
        members[edge.group_key].append(edge)
    return {key: tuple(edges) for key, edges in members.items()}, tuple(gaps)


def _audience(grant: Grant, principal: Principal, subject: Principal) -> str | None:
    if principal.kind == "domain":
        if not principal.domain or not subject.domain:
            return "unknown_domain"
        if principal.domain != subject.domain:
            return "outside_domain"
    if grant.discoverable is not True or grant.requires_key is not False:
        return "unknown_link_or_key"
    return None


def _resolve(
    snapshot: Snapshot, subjects: tuple[PrincipalKey, ...], grants: tuple[Grant, ...]
) -> _Resolved:
    people = {p.key: p for p in snapshot.principals}
    permissions = Counter(p.permission_key for p in people.values() if p.permission_key)
    members, group_gaps = _group_index(snapshot, people)
    groups = {}
    paths: _Resolved = {}
    for grant in grants:
        if grant.view == "published":
            continue
        principal = people.get(grant.principal_key)
        for key in subjects:
            subject = people[key]
            chains = ()
            gaps = []
            if principal is None:
                gaps.append(Gap("unknown_principal", grant.item_key, subject_key=key))
            elif principal.kind in ("anyone", "domain"):
                reason = _audience(grant, principal, subject)
                if reason == "outside_domain":
                    continue
                if reason:
                    gaps.append(Gap(reason, grant.item_key, subject_key=key))
                else:
                    chains = ((),)
            elif (
                not principal.permission_key
                or permissions[principal.permission_key] != 1
                or principal.permission_key != grant.permission_key
            ):
                gaps.append(Gap("ambiguous_identity", grant.item_key, subject_key=key))
            elif principal.kind == "user":
                if principal.key != key:
                    continue
                chains = ((),)
            else:
                pair = (principal.key, key)
                if pair not in groups:
                    groups[pair] = membership_paths(*pair, members, group_gaps)
                chains, unresolved = groups[pair]
                gaps.extend(unresolved)

            paths[grant, key] = tuple(Path(grant, chain) for chain in chains) + tuple(
                Path(grant, gaps=(gap,)) for gap in gaps
            )
    return paths


def _parent_first(
    items: dict[ItemKey, Item],
) -> abc.Iterator[tuple[Item, tuple[Gap, ...]]]:
    children = defaultdict(list)
    roots = []
    for key in sorted(items):
        item = items[key]
        parent = items.get(item.parent_key)
        if item.kind == "drive":
            roots.append((item, ()))
        elif (
            parent is None
            or parent.drive_key != item.drive_key
            or parent.kind == "file"
        ):
            roots.append((item, (Gap("missing_parent", key),)))
        else:
            children[parent.key].append(item)

    remaining = set(items)
    queue = deque(roots)
    while remaining:
        if not queue:
            # A disconnected component with no root must contain a parent cycle.
            root = min(remaining)
            queue.append((items[root], (Gap("parent_cycle", root),)))
        item, gaps = queue.popleft()
        if item.key in remaining:
            remaining.remove(item.key)
            yield item, gaps
            queue.extend((child, ()) for child in children[item.key])


def _could_manage_drive(grant: Grant) -> bool:
    return grant.source_kind == "drive" and grant.effective_role in (
        Role.MANAGER,
        None,
        Role.NONE,
    )


def _source_path(item: Item, grant: Grant) -> Path:
    role = grant.effective_role
    if grant.deleted:
        reason = "deleted_principal"
    elif grant.evidence != "confirmed":
        reason = "uncertain_grant"
    elif role in (None, Role.NONE):
        reason = "unsupported_role"
    elif grant.view == "metadata" and (item.kind != "folder" or role != Role.VIEWER):
        reason = "unsupported_metadata"
    elif grant.view not in (None, "metadata", "published"):
        reason = "unsupported_view"
    else:
        return Path(grant)
    return Path(grant, gaps=(Gap(reason, item.key),))


def _detail(grant: Grant, origin: ItemKey | None):
    return (
        origin,
        grant.principal_key,
        grant.permission_key,
        grant.source_kind,
        grant.effective_role,
        grant.view,
    )


def _walk(
    snapshot: Snapshot,
    grants: tuple[Grant, ...],
    resolved: _Resolved,
    subjects: tuple[PrincipalKey, ...],
) -> abc.Iterator[tuple[Item, list[Path], list[Path], tuple[Gap, ...]]]:
    items = {item.key: item for item in snapshot.items}
    by_item = defaultdict(list)
    coverage = defaultdict(list)
    for grant in grants:
        by_item[grant.item_key].append(grant)
    for gap in snapshot.gaps:
        if gap.group_key is None:
            coverage[gap.item_key].append(gap)

    contexts = {}
    for item, missing in _parent_first(items):
        incoming, blocked, parent_gaps = ((), (), ())
        if not missing and item.kind != "drive":
            incoming, blocked, parent_gaps = contexts[item.parent_key]
        gaps = [*parent_gaps, *missing, *coverage[item.key]]
        if not item.inspected:
            gaps.append(Gap("uninspected", item.key))

        # Reconcile observations even when a higher boundary already blocked the source.
        details = {_detail(p.grant, p.grant.item_key) for p in (*incoming, *blocked)}
        active = []
        stopped = list(blocked)
        for path in incoming:
            grant = path.grant
            if (
                item.kind != "folder"
                or item.limited is False
                or _could_manage_drive(grant)
            ):
                active.append(path)
            elif item.limited is None:
                gap = Gap("unknown_boundary", item.key)
                active.append(Path(grant, gaps=(*path.gaps, gap)))
            else:
                stopped.append(Path(grant, gaps=path.gaps, blocked_at=item.key))

        for row in by_item[item.key]:
            direct = (
                row.inherited is False
                and row.origin_key in (None, item.key)
                and (row.source_kind != "drive" or item.kind == "drive")
            )
            if direct or row.view == "metadata":
                active.append(_source_path(item, row))
            elif (
                row.inherited is not True or _detail(row, row.origin_key) not in details
            ):
                if not subjects:
                    gaps.append(Gap("unreconciled_detail", item.key))
                for key in subjects:
                    if resolved.get((row, key)):
                        gaps.append(
                            Gap(
                                "unreconciled_detail",
                                item.key,
                                subject_key=key,
                                ceiling=row.effective_role or Role.MANAGER,
                            )
                        )

        # Only ordinary content paths can reach another item.
        contexts[item.key] = (
            tuple(p for p in active if p.grant.view not in ("metadata", "published")),
            tuple(stopped),
            tuple(gaps),
        )
        if item.in_scope:
            yield item, active, stopped, (*coverage[None], *gaps)


def _individual_paths(
    sources: list[Path], key: PrincipalKey, resolved: _Resolved
) -> tuple[Path, ...]:
    paths = []
    for source in sources:
        for path in resolved.get((source.grant, key), ()):
            if source.blocked_at is None and not source.gaps:
                paths.append(path)
            else:
                paths.append(
                    Path(
                        source.grant,
                        path.memberships,
                        (*path.gaps, *source.gaps),
                        source.blocked_at,
                    )
                )
    return tuple(paths)


def _access(
    item: Item,
    key: PrincipalKey,
    paths: tuple[Path, ...],
    blocked: tuple[Path, ...],
    coverage: tuple[Gap, ...],
) -> Access:
    gaps = [g for g in coverage if g.subject_key in (None, key)]
    lower = Role.NONE
    upper = max((g.ceiling for g in gaps), default=Role.NONE)
    metadata = False
    uncertain_metadata = bool(gaps) or any(p.blocked_at == item.key for p in blocked)
    for path in paths:
        grant = path.grant
        gaps.extend(path.gaps)
        role = grant.effective_role
        possible = bool(path.gaps)
        if grant.view == "metadata":
            metadata |= not possible
            uncertain_metadata |= possible
            continue
        rank = role or Role.MANAGER
        upper = max(upper, rank)
        if not possible:
            lower = max(lower, rank)
            metadata = True
    if not metadata and (uncertain_metadata or upper):
        metadata = None
    return Access(
        key,
        item.key,
        lower,
        upper,
        metadata,
        paths,
        blocked,
        tuple(dict.fromkeys(gaps)),
    )


def _current_grants(snapshot: Snapshot, at: datetime) -> tuple[Grant, ...]:
    expired = {
        _detail(g, g.item_key)
        for g in snapshot.grants
        if g.inherited is False and g.expiry is not None and g.expiry <= at
    }
    grants = []
    for grant in dict.fromkeys(snapshot.grants):
        if grant.expiry is not None and grant.expiry <= at:
            continue
        if grant.inherited and _detail(grant, grant.origin_key) in expired:
            continue
        grants.append(grant)
    grants.sort(key=lambda g: (g.item_key, g.permission_key, g.detail_index))
    return tuple(grants)


def evaluate(
    snapshot: Snapshot, subjects: tuple[PrincipalKey, ...], at: datetime
) -> Evaluation:
    """Evaluate the requested people using only the supplied evidence and UTC instant."""
    require_utc(at)
    keys = tuple(sorted(set(subjects)))
    grants = _current_grants(snapshot, at)
    users = {p.key for p in snapshot.principals if p.kind == "user"}
    missing = tuple(
        Gap("unknown_subject", subject_key=k) for k in keys if k not in users
    )
    resolved = _resolve(snapshot, tuple(k for k in keys if k in users), grants)
    rows = []
    exposures = []
    gaps = [*snapshot.gaps, *missing]
    for item, active, blocked, coverage in _walk(snapshot, grants, resolved, keys):
        gaps.extend(coverage)
        gaps.extend(gap for path in active for gap in path.gaps)
        exposures.extend((item.key, path.grant) for path in active)
        for key in keys:
            paths = _individual_paths(active, key, resolved)
            stopped = _individual_paths(blocked, key, resolved)
            row = _access(item, key, paths, stopped, (*coverage, *missing))
            rows.append(row)
            gaps.extend(row.gaps)
    return Evaluation(at, tuple(rows), tuple(exposures), tuple(dict.fromkeys(gaps)))
