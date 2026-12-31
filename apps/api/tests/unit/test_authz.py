from hypothesis import given
from hypothesis import strategies as st

from app.core.authz import AccessLevel, PageAction, PageRule, Role, page_access, page_allows

LEVELS = st.sampled_from(AccessLevel)
RULES = st.lists(st.builds(PageRule, inherits=st.booleans(), granted=LEVELS), max_size=8)

NONE, VIEW, EDIT, FULL = (
    AccessLevel.NONE,
    AccessLevel.CAN_VIEW,
    AccessLevel.CAN_EDIT,
    AccessLevel.FULL_ACCESS,
)


def test_members_get_the_default_and_guests_nothing() -> None:
    assert page_access(Role.MEMBER, EDIT, [PageRule()]) == EDIT
    assert page_access(Role.GUEST, EDIT, [PageRule()]) == NONE


def test_sharing_applies_to_everything_below() -> None:
    assert page_access(Role.GUEST, EDIT, [PageRule(), PageRule(granted=VIEW), PageRule()]) == VIEW


def test_a_page_that_does_not_inherit_starts_over() -> None:
    private = PageRule(inherits=False)

    assert page_access(Role.MEMBER, FULL, [PageRule(granted=FULL), private]) == NONE
    assert page_access(Role.MEMBER, FULL, [private, PageRule(granted=VIEW)]) == VIEW


@given(RULES, LEVELS)
def test_owners_and_admins_always_have_full_access(
    rules: list[PageRule], default: AccessLevel
) -> None:
    assert page_access(Role.OWNER, default, rules) == FULL
    assert page_access(Role.ADMIN, default, rules) == FULL


@given(RULES, LEVELS, st.sampled_from([Role.MEMBER, Role.GUEST]), LEVELS)
def test_sharing_never_takes_access_away(
    rules: list[PageRule], default: AccessLevel, role: Role, granted: AccessLevel
) -> None:
    before = page_access(role, default, [*rules, PageRule()])
    after = page_access(role, default, [*rules, PageRule(granted=granted)])

    assert after.rank == max(before.rank, granted.rank)


@given(RULES, LEVELS)
def test_guests_never_have_more_access_than_members(
    rules: list[PageRule], default: AccessLevel
) -> None:
    guest = page_access(Role.GUEST, default, rules)
    assert guest.rank <= page_access(Role.MEMBER, default, rules).rank


def test_every_action_needs_its_level() -> None:
    allowed = {level: {a for a in PageAction if page_allows(level, a)} for level in AccessLevel}

    assert allowed == {
        NONE: set(),
        VIEW: {PageAction.VIEW},
        AccessLevel.CAN_COMMENT: {PageAction.VIEW, PageAction.COMMENT},
        EDIT: {PageAction.VIEW, PageAction.COMMENT, PageAction.EDIT},
        FULL: set(PageAction),
    }
