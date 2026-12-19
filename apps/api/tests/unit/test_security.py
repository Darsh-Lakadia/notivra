from argon2 import PasswordHasher, Type, extract_parameters

from app.core import security
from app.core.security import csrf_token, hash_password, hash_token, needs_rehash, new_token


async def test_passwords_are_hashed_with_argon2id_and_a_random_salt() -> None:
    first, second = await hash_password("secret"), await hash_password("secret")

    assert first != second
    assert extract_parameters(first).type is Type.ID
    assert await security.verify_password("secret", first)
    assert not await security.verify_password("Secret", first)


async def test_a_missing_account_costs_as_much_as_a_wrong_password() -> None:
    """Otherwise the response time would reveal which addresses have an account."""
    # The dummy hash must use the current parameters, or it would take less or more time.
    assert not needs_rehash(security._DUMMY_HASH)
    assert not await security.verify_password("anything", None)


async def test_a_damaged_hash_never_matches() -> None:
    assert not await security.verify_password("secret", "not a hash")


async def test_old_parameters_are_detected() -> None:
    assert needs_rehash(PasswordHasher(time_cost=1, memory_cost=8192).hash("secret"))
    assert not needs_rehash(await hash_password("secret"))


def test_tokens_are_unique_and_derived_values_do_not_reveal_them() -> None:
    token = new_token()

    assert token != new_token()
    assert len(token) == 43  # 256 bits
    assert token.encode() not in hash_token(token)
    assert csrf_token(token) == csrf_token(token) != csrf_token(new_token())
