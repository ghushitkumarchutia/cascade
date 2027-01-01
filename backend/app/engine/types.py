from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import IntEnum
from typing import Literal, NewType

DriveKey = NewType("DriveKey", str)
ItemKey = NewType("ItemKey", str)
PrincipalKey = NewType("PrincipalKey", str)
PermissionKey = NewType("PermissionKey", str)
DirectoryKey = NewType("DirectoryKey", str)


class Role(IntEnum):
    NONE = 0
    VIEWER = 1
    COMMENTER = 2
    CONTRIBUTOR = 3
    CONTENT_MANAGER = 4
    MANAGER = 5


def require_utc(value: datetime) -> None:
    if value.utcoffset() != timedelta(0):
        raise ValueError("Expected a timezone-aware UTC timestamp")


@dataclass(frozen=True, slots=True)
class Item:
    key: ItemKey
    drive_key: DriveKey
    parent_key: ItemKey | None
    kind: Literal["drive", "folder", "file"]
    label: str
    limited: bool | None = False
    inspected: bool = True
    in_scope: bool = True


@dataclass(frozen=True, slots=True)
class Principal:
    key: PrincipalKey
    kind: Literal["user", "group", "domain", "anyone"]
    label: str
    affiliation: Literal["internal", "external", "unknown"] = "unknown"
    permission_key: PermissionKey | None = None
    directory_key: DirectoryKey | None = None
    domain: str | None = None


@dataclass(frozen=True, slots=True)
class Grant:
    item_key: ItemKey
    principal_key: PrincipalKey
    permission_key: PermissionKey
    role: Role | None
    source_kind: Literal["drive", "item"] = "item"
    origin_key: ItemKey | None = None
    inherited: bool | None = False
    detail_index: int = 0
    detail_role: Role | None = None
    view: str | None = None
    expiry: datetime | None = None
    discoverable: bool | None = None
    requires_key: bool | None = False
    deleted: bool = False
    evidence: Literal["confirmed", "uncertain"] = "confirmed"

    def __post_init__(self) -> None:
        if self.expiry is not None:
            require_utc(self.expiry)

    @property
    def effective_role(self) -> Role | None:
        return self.detail_role if self.detail_role is not None else self.role


@dataclass(frozen=True, slots=True)
class Membership:
    group_key: PrincipalKey
    member_key: PrincipalKey | None
    member_kind: Literal["user", "group", "unknown"]
    status: Literal["active", "blocked", "hidden", "ambiguous", "deleted"] = "active"


@dataclass(frozen=True, slots=True)
class Gap:
    reason: str
    item_key: ItemKey | None = None
    group_key: PrincipalKey | None = None
    subject_key: PrincipalKey | None = None
    ceiling: Role = Role.MANAGER


@dataclass(frozen=True, slots=True)
class Snapshot:
    observed_at: datetime
    items: tuple[Item, ...]
    principals: tuple[Principal, ...]
    grants: tuple[Grant, ...]
    memberships: tuple[Membership, ...] = ()
    gaps: tuple[Gap, ...] = ()

    def __post_init__(self) -> None:
        require_utc(self.observed_at)


@dataclass(frozen=True, slots=True)
class Path:
    grant: Grant
    memberships: tuple[Membership, ...] = ()
    gaps: tuple[Gap, ...] = ()
    blocked_at: ItemKey | None = None


@dataclass(frozen=True, slots=True)
class Access:
    subject_key: PrincipalKey
    item_key: ItemKey
    lower_rank: Role
    upper_rank: Role
    metadata: bool | None
    paths: tuple[Path, ...]
    blocked_paths: tuple[Path, ...]
    gaps: tuple[Gap, ...]

    @property
    def state(self) -> Literal["content", "metadata_only", "none", "unresolved"]:
        if self.lower_rank > Role.NONE:
            return "content"
        if self.upper_rank > Role.NONE or self.metadata is None:
            return "unresolved"
        return "metadata_only" if self.metadata else "none"


@dataclass(frozen=True, slots=True)
class Evaluation:
    at: datetime
    access: tuple[Access, ...]
    exposures: tuple[tuple[ItemKey, Grant], ...]
    gaps: tuple[Gap, ...]

    def for_pair(self, subject_key: PrincipalKey, item_key: ItemKey) -> Access:
        for row in self.access:
            if row.subject_key == subject_key and row.item_key == item_key:
                return row
        raise KeyError((subject_key, item_key))


ENGINE_VERSION = "0.1.0"

type Verdict = Literal["passed", "unresolved", "failed"]
type Policy = Literal["passed", "unresolved", "failed", "unevaluated"]
type Agreement = Literal["match", "different", "inconclusive"]


@dataclass(frozen=True, slots=True)
class GrantChange:
    action: Literal["add", "change", "remove"]
    principal_key: PrincipalKey | None = None
    role: Role | None = None
    permission_key: PermissionKey | None = None
    item_key: ItemKey | None = None
    detail_index: int | None = None


@dataclass(frozen=True, slots=True)
class Proposal:
    root_key: ItemKey
    limited: bool = False
    changes: tuple[GrantChange, ...] = ()


@dataclass(frozen=True, slots=True)
class Rule:
    id: str
    kind: Literal["retain", "lose", "minimum", "maximum", "no_external", "no_public"]
    subject_key: PrincipalKey | None = None
    scope: Literal["root", "subtree"] = "subtree"
    threshold: Role | None = None

    def __post_init__(self) -> None:
        if not self.id.strip() or self.scope not in ("root", "subtree"):
            raise ValueError("Expected a rule ID and a valid scope")
        if self.kind not in (
            "retain",
            "lose",
            "minimum",
            "maximum",
            "no_external",
            "no_public",
        ):
            raise ValueError("Unknown rule kind")
        personal = self.kind not in ("no_external", "no_public")
        if personal != (self.subject_key is not None) or self.subject_key == "":
            raise ValueError("Only personal rules take a subject")
        if self.kind in ("minimum", "maximum"):
            if not isinstance(self.threshold, Role):
                raise ValueError("Expected a role threshold")
        elif self.threshold is not None:
            raise ValueError("Unexpected role threshold")


@dataclass(frozen=True, slots=True)
class Conflict:
    subject_key: PrincipalKey
    item_key: ItemKey
    minimum: Role
    maximum: Role
    rule_ids: tuple[str, str]
    memberships: tuple[Membership, ...] = ()


@dataclass(frozen=True, slots=True)
class Finding:
    rule: Rule
    item_key: ItemKey
    subject_key: PrincipalKey | None
    status: Literal["failed", "unresolved"]
    reason: str
    action: str
    lower_rank: Role | None = None
    upper_rank: Role | None = None
    source: Grant | None = None
    memberships: tuple[Membership, ...] = ()
    gaps: tuple[Gap, ...] = ()


@dataclass(frozen=True, slots=True)
class RuleResult:
    status: Policy
    outcomes: tuple[tuple[str, Verdict], ...] = ()
    findings: tuple[Finding, ...] = ()
    gaps: tuple[Gap, ...] = ()
    rules: tuple[Rule, ...] = ()
    root_key: ItemKey | None = None


@dataclass(frozen=True, slots=True)
class PairChange:
    subject_key: PrincipalKey | None
    item_key: ItemKey
    before: Access | None
    after: Access | None
    change: Literal[
        "unchanged",
        "fully_removed",
        "partially_retained",
        "upgraded",
        "downgraded",
        "gained",
        "unresolved",
    ]
    differences: tuple[str, ...]
    gaps: tuple[Gap, ...]
    before_exposures: tuple[Grant, ...]
    after_exposures: tuple[Grant, ...]
    before_item: Item | None
    after_item: Item | None

    @property
    def paths(self) -> tuple[Path, ...] | None:
        return self.after.paths if self.after else None

    @property
    def blocked_paths(self) -> tuple[Path, ...] | None:
        return self.after.blocked_paths if self.after else None


@dataclass(frozen=True, slots=True)
class Prediction:
    baseline_id: str
    proposal: Proposal
    subjects: tuple[PrincipalKey, ...]
    rules: tuple[Rule, ...]
    snapshot: Snapshot
    evaluation: Evaluation
    changes: tuple[PairChange, ...] = ()
    engine_version: str = ENGINE_VERSION


@dataclass(frozen=True, slots=True)
class VerificationResult:
    agreement: Agreement
    policy: RuleResult
    coverage: Literal["complete", "incomplete"]
    changes: tuple[PairChange, ...]
    gaps: tuple[Gap, ...]
    membership_changes: tuple[Membership, ...] = ()

    @property
    def changed_pairs(self) -> tuple[PairChange, ...]:
        return tuple(
            pair
            for pair in self.changes
            if pair.subject_key is not None
            and any(
                d in ("role", "metadata", "paths", "blocked_paths")
                for d in pair.differences
            )
        )

    @property
    def changed_pair_count(self) -> int:
        return len(self.changed_pairs)

    @property
    def changed_person_count(self) -> int:
        return len({pair.subject_key for pair in self.changed_pairs})

    @property
    def verified(self) -> bool:
        return (
            self.agreement == "match"
            and self.policy.status == "passed"
            and self.coverage == "complete"
        )


def scope_keys(snapshot: Snapshot, root_key: ItemKey) -> tuple[ItemKey, ...]:
    """Select just the chosen root and its in-scope descendants by stable key."""
    children = {}
    for item in snapshot.items:
        if item.in_scope:
            children.setdefault(item.parent_key, []).append(item.key)
    if not any(item.key == root_key and item.in_scope for item in snapshot.items):
        return ()
    keys = set()
    pending = [root_key]
    while pending:
        key = pending.pop()
        if key not in keys:
            keys.add(key)
            pending.extend(children.get(key, ()))
    return tuple(sorted(keys))
