from dataclasses import replace

from app.engine.types import Grant, GrantChange, Principal, Proposal, Role, Snapshot


def _target(people: tuple[Principal, ...], change: GrantChange) -> Principal:
    matches = [
        p
        for p in people
        if (change.principal_key is None or p.key == change.principal_key)
        and (change.permission_key is None or p.permission_key == change.permission_key)
    ]
    if len(matches) != 1 or not (change.principal_key or change.permission_key):
        raise ValueError("Expected one known principal or permission")
    target = matches[0]
    if (
        target.kind not in ("user", "group")
        or sum(p.key == target.key for p in people) != 1
        or not target.permission_key
        or sum(p.permission_key == target.permission_key for p in people) != 1
        or (
            target.directory_key
            and sum(p.directory_key == target.directory_key for p in people) != 1
        )
    ):
        raise ValueError("Expected an identified person or group")
    return target


def _supported(role: Role | None) -> bool:
    return isinstance(role, Role) and Role.VIEWER <= role <= Role.CONTENT_MANAGER


def apply_proposal(snapshot: Snapshot, proposal: Proposal) -> Snapshot:
    """Overlay supported folder edits without rewriting the observations below it."""
    roots = [i for i in snapshot.items if i.key == proposal.root_key]
    if len(roots) != 1 or not roots[0].in_scope or roots[0].kind != "folder":
        raise ValueError("Choose an in-scope folder")
    root = roots[0]
    if any(i.key == root.parent_key and i.in_scope for i in snapshot.items):
        raise ValueError("A child folder cannot be edited")
    if type(proposal.limited) is not bool:
        raise ValueError("Expected a limited-access flag")

    root_grants = {}
    identities = snapshot.identities()
    for grant in snapshot.grants:
        if grant.item_key == root.key:
            root_grants.setdefault(grant.principal_key, []).append(grant)
    edits = {}
    additions = []
    seen = set()
    for change in proposal.changes:
        if change.item_key not in (None, root.key):
            raise ValueError("Changes must target the chosen root")
        if change.detail_index is not None and (
            type(change.detail_index) is not int or change.detail_index < 0
        ):
            raise ValueError("Invalid permission detail index")
        if change.action not in ("add", "change", "remove"):
            raise ValueError("Unsupported permission operation")
        if change.action == "remove":
            if change.role is not None:
                raise ValueError("A removal has no role")
        elif not _supported(change.role):
            raise ValueError("Unsupported direct role")

        target = _target(snapshot.principals, change)
        if target.key in seen:
            raise ValueError("Duplicate principal edit")
        seen.add(target.key)
        details = root_grants.get(target.key, ())
        candidates = {g for g in details if g.inherited is not True}
        if identities.get(target.key) != target or any(
            g.permission_key != target.permission_key for g in details
        ):
            raise ValueError("The target identity conflicts with recorded grants")
        if change.action == "add":
            if (
                not change.principal_key
                or change.detail_index is not None
                or candidates
            ):
                raise ValueError(
                    "Addition requires a known target without a direct grant"
                )
            index = max((g.detail_index for g in details), default=-1) + 1
            additions.append(
                Grant(
                    root.key,
                    target.key,
                    target.permission_key,
                    change.role,
                    detail_index=index,
                )
            )
            continue

        if change.detail_index is not None:
            candidates = {
                g for g in candidates if g.detail_index == change.detail_index
            }
        if len(candidates) != 1:
            raise ValueError("Expected exactly one direct root grant")
        grant = candidates.pop()
        if (
            grant.inherited is not False
            or grant.source_kind != "item"
            or grant.origin_key not in (None, root.key)
            or grant.permission_key != target.permission_key
            or grant.deleted
            or grant.evidence != "confirmed"
            or grant.view is not None
            or not _supported(grant.effective_role)
        ):
            raise ValueError("Only confirmed ordinary direct grants can be edited")
        edits[grant] = (
            None
            if change.action == "remove"
            else replace(
                grant,
                role=change.role,
                detail_role=change.role if grant.detail_role is not None else None,
            )
        )

    items = snapshot.items
    if proposal.limited and root.limited is not True:
        items = tuple(
            replace(i, limited=True) if i.key == root.key else i for i in items
        )
    kept = tuple(
        current
        for grant in snapshot.grants
        if (current := edits.get(grant, grant)) is not None
    )
    references = {
        g.permission_key
        for g in snapshot.grants
        if g.inherited is True and g.origin_key == root.key
    }
    retired = tuple(
        g for g in edits if edits[g] != g and g.permission_key in references
    )
    return replace(
        snapshot,
        items=items,
        grants=(*kept, *additions),
        _superseded=(*snapshot._superseded, *retired),
    )
