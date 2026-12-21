"""Passwords are stored as salted, slow hashes, and accounts made with the old unsalted hashes still sign in."""
import base64
import hashlib

import pytest

import passwords
from passwords import hash_password, is_legacy_hash, needs_rehash, verify_password

DEFAULT_ITERATIONS = passwords.ITERATIONS   # read on import, before any test lowers it


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    """Hash with a handful of iterations, so the tests stay fast. The real count is checked separately."""
    monkeypatch.setattr(passwords, "ITERATIONS", 10)


def old_style_hash(password):
    return hashlib.sha256(password.encode()).hexdigest()


def b64(data):
    return base64.b64encode(data).decode("ascii")


def test_real_hashes_use_600000_iterations(monkeypatch):
    assert DEFAULT_ITERATIONS == 600_000
    monkeypatch.setattr(passwords, "ITERATIONS", DEFAULT_ITERATIONS)

    stored = hash_password("correct horse")

    assert stored.split("$")[1] == "600000"
    assert verify_password("correct horse", stored)
    assert not needs_rehash(stored)


def test_stored_value_names_the_algorithm_iterations_salt_and_hash():
    stored = hash_password("pässwörd ✓")

    algorithm, iterations, salt, digest = stored.split("$")
    salt, digest = base64.b64decode(salt), base64.b64decode(digest)
    assert algorithm == "pbkdf2_sha256"
    assert iterations == "10"
    assert len(salt) == 16
    assert digest == hashlib.pbkdf2_hmac("sha256", "pässwörd ✓".encode("utf-8"), salt, 10)


def test_same_password_gives_a_different_hash_each_time():
    first, second = hash_password("secret"), hash_password("secret")

    assert first != second
    assert first.split("$")[2] != second.split("$")[2]    # different salts
    assert verify_password("secret", first) and verify_password("secret", second)


@pytest.mark.parametrize("password", ["secret", "", "pässwörd ✓", "with $ signs $"])
def test_right_password_verifies(password):
    assert verify_password(password, hash_password(password))


def test_wrong_password_does_not_verify():
    stored = hash_password("secret")

    assert not verify_password("Secret", stored)
    assert not verify_password("secret ", stored)
    assert not verify_password("", stored)


def test_hash_from_the_database_as_bytes_still_verifies():
    stored = hash_password("secret")

    assert verify_password("secret", stored.encode("ascii"))
    assert verify_password("secret", bytearray(stored.encode("ascii")))


def _corrupt_values():
    good = hash_password("secret")
    algorithm, iterations, salt, digest = good.split("$")
    return {
        "empty": "",
        "none": None,
        "a number": 12345,
        "algorithm only": algorithm,
        "missing hash": f"{algorithm}${iterations}${salt}",
        "extra field": f"{good}$extra",
        "unknown algorithm": f"md5${iterations}${salt}${digest}",
        "zero iterations": f"{algorithm}$0${salt}${digest}",
        "negative iterations": f"{algorithm}$-10${salt}${digest}",
        "iterations not a number": f"{algorithm}$ten${salt}${digest}",
        "non-ASCII digits": f"{algorithm}$\u0661\u0660${salt}${digest}",
        "huge iteration count": f"{algorithm}$999999999${salt}${digest}",
        "very long iteration count": f"{algorithm}${'9' * 5000}${salt}${digest}",
        "salt not base64": f"{algorithm}${iterations}$!!!${digest}",
        "empty salt": f"{algorithm}${iterations}$${digest}",
        "hash not base64": f"{algorithm}${iterations}${salt}$not*base64",
        "hash too short": f"{algorithm}${iterations}${salt}${b64(bytes(16))}",
        "non-ASCII hash": f"{algorithm}${iterations}${salt}$é",
        "63 hex digits": "a" * 63,
        "65 hex digits": "a" * 65,
        "64 characters, not hex": "g" * 64,
        "bytes, not ASCII": b"\xff\xfe",
    }


@pytest.mark.parametrize("name", list(_corrupt_values()))
def test_corrupt_or_unknown_stored_value_is_rejected_without_hashing(name, monkeypatch):
    stored = _corrupt_values()[name]

    def must_not_hash(*args):
        raise AssertionError("a corrupt stored value should be rejected before hashing")

    monkeypatch.setattr(passwords, "_pbkdf2", must_not_hash)
    assert verify_password("secret", stored) is False
    assert needs_rehash(stored) is True     # never treated as up to date


def test_old_unsalted_hash_still_verifies():
    stored = old_style_hash("secret")

    assert is_legacy_hash(stored)
    assert verify_password("secret", stored)
    assert verify_password("secret", stored.upper())
    assert verify_password("pässwörd ✓", old_style_hash("pässwörd ✓"))
    assert not verify_password("wrong", stored)
    assert needs_rehash(stored)


def test_new_hashes_are_not_mistaken_for_old_ones():
    assert not is_legacy_hash(hash_password("secret"))


def test_both_kinds_of_hash_are_compared_in_constant_time(monkeypatch):
    calls = []
    real = passwords.hmac.compare_digest
    monkeypatch.setattr(passwords.hmac, "compare_digest", lambda a, b: (calls.append((a, b)), real(a, b))[1])

    verify_password("secret", hash_password("secret"))
    verify_password("secret", old_style_hash("secret"))

    assert len(calls) == 2


def test_current_hash_does_not_need_rehashing():
    assert not needs_rehash(hash_password("secret"))


def test_hash_with_fewer_iterations_still_verifies_but_needs_rehashing(monkeypatch):
    monkeypatch.setattr(passwords, "ITERATIONS", 5)
    older = hash_password("secret")
    monkeypatch.setattr(passwords, "ITERATIONS", 10)

    assert verify_password("secret", older)
    assert needs_rehash(older)


def test_hash_with_more_iterations_is_not_weakened(monkeypatch):
    monkeypatch.setattr(passwords, "ITERATIONS", 20)
    stronger = hash_password("secret")
    monkeypatch.setattr(passwords, "ITERATIONS", 10)

    assert verify_password("secret", stronger)
    assert not needs_rehash(stronger)


def test_hash_with_a_shorter_salt_needs_rehashing():
    salt = bytes(8)
    digest = hashlib.pbkdf2_hmac("sha256", b"secret", salt, 10)
    stored = f"pbkdf2_sha256$10${b64(salt)}${b64(digest)}"

    assert verify_password("secret", stored)
    assert needs_rehash(stored)


def test_stored_value_fits_the_database_column():
    import database

    assert len(hash_password("secret")) <= database.PASSWORD_COLUMN_LENGTH


def test_minimum_length_for_new_passwords_is_8():
    assert passwords.MIN_LENGTH == 8


def test_unknown_user_is_rejected_after_the_same_hashing_work(monkeypatch):
    monkeypatch.setattr(passwords, "ITERATIONS", 10)
    hashed = []
    real = passwords._pbkdf2
    monkeypatch.setattr(passwords, "_pbkdf2", lambda pw, salt, n: hashed.append((n, len(salt))) or real(pw, salt, n))

    assert passwords.reject_unknown_user("anything") is False
    assert hashed == [(10, passwords.SALT_BYTES)]
