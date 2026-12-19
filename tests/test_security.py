from backend.core.security import hash_password, hash_token, new_token, verify_password


def test_hash_is_not_the_password_and_verifies():
    stored = hash_password("koko1234")

    assert "koko1234" not in stored
    assert stored.startswith("scrypt$")
    assert verify_password("koko1234", stored)


def test_wrong_password_is_rejected():
    assert not verify_password("koko12345", hash_password("koko1234"))


def test_same_password_gets_a_different_salt_each_time():
    assert hash_password("koko1234") != hash_password("koko1234")


def test_malformed_hash_is_rejected():
    assert not verify_password("koko1234", "not-a-hash")


def test_tokens_are_random_and_only_their_hash_is_kept():
    token = new_token()

    assert token != new_token() and len(token) >= 40
    assert hash_token(token) == hash_token(token) and token not in hash_token(token)
