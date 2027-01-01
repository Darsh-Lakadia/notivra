"""Who may do what. Pure rules without a database, so every combination can be tested.

Services load the facts (such as the actor's role) and ask these functions.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    """What a person is in one workspace."""

    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    GUEST = "guest"


class AccessLevel(StrEnum):
    """What a person may do with one page."""

    NONE = "none"
    CAN_VIEW = "can_view"
    CAN_COMMENT = "can_comment"
    CAN_EDIT = "can_edit"
    FULL_ACCESS = "full_access"

    @property
    def rank(self) -> int:
        return list(AccessLevel).index(self)


class WorkspaceAction(StrEnum):
    VIEW = "view"
    LEAVE = "leave"
    VIEW_MEMBERS = "view_members"
    CREATE_PAGE = "create_page"
    INVITE = "invite"
    MANAGE_MEMBERS = "manage_members"
    UPDATE = "update"
    DELETE = "delete"


_EVERYONE = frozenset(Role)
_MANAGERS = frozenset({Role.OWNER, Role.ADMIN})

_ROLES: dict[WorkspaceAction, frozenset[Role]] = {
    WorkspaceAction.VIEW: _EVERYONE,
    # The owner must hand over the workspace first.
    WorkspaceAction.LEAVE: _EVERYONE - {Role.OWNER},
    WorkspaceAction.VIEW_MEMBERS: _EVERYONE - {Role.GUEST},
    WorkspaceAction.CREATE_PAGE: _EVERYONE - {Role.GUEST},
    WorkspaceAction.INVITE: _MANAGERS,
    WorkspaceAction.MANAGE_MEMBERS: _MANAGERS,
    WorkspaceAction.UPDATE: _MANAGERS,
    WorkspaceAction.DELETE: frozenset({Role.OWNER}),
}


def workspace_allows(role: Role, action: WorkspaceAction, *, members_can_invite: bool) -> bool:
    if action is WorkspaceAction.INVITE and role is Role.MEMBER:
        return members_can_invite
    return role in _ROLES[action]


def may_grant_role(actor: Role, role: Role) -> bool:
    """Nobody can hand out more than they have. Ownership is transferred, not granted."""
    if actor in _MANAGERS:
        return role is not Role.OWNER
    return role in (Role.MEMBER, Role.GUEST)


class PageAction(StrEnum):
    VIEW = "view"
    COMMENT = "comment"
    EDIT = "edit"
    # Change who has access, and everything that cannot be undone.
    MANAGE = "manage"


_REQUIRED_LEVEL = {
    PageAction.VIEW: AccessLevel.CAN_VIEW,
    PageAction.COMMENT: AccessLevel.CAN_COMMENT,
    PageAction.EDIT: AccessLevel.CAN_EDIT,
    PageAction.MANAGE: AccessLevel.FULL_ACCESS,
}


@dataclass(frozen=True, slots=True)
class PageRule:
    """What one page says about the actor's access to itself and the pages below it."""

    # False starts over: nothing from the pages above applies.
    inherits: bool = True
    # The most that was shared with the actor on this very page.
    granted: AccessLevel = AccessLevel.NONE


def page_access(role: Role, default: AccessLevel, rules: Iterable[PageRule]) -> AccessLevel:
    """The actor's access to a page. `rules` go from the top of the workspace to the page itself.

    Sharing only ever adds access. To take some away, a page stops inheriting.
    """
    if role in _MANAGERS:
        return AccessLevel.FULL_ACCESS
    access = default if role is Role.MEMBER else AccessLevel.NONE
    for rule in rules:
        inherited = access if rule.inherits else AccessLevel.NONE
        access = max(inherited, rule.granted, key=lambda level: level.rank)
    return access


def page_allows(access: AccessLevel, action: PageAction) -> bool:
    return access.rank >= _REQUIRED_LEVEL[action].rank
