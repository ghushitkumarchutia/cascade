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
