"""Password hashing for accounts.

Passwords are stored as salted PBKDF2-HMAC-SHA256 hashes, in the form

    pbkdf2_sha256$<iterations>$<salt>$<hash>

with the salt and hash in base64. Each password gets its own random salt, so the
same password gives a different stored value every time.

The iteration count is stored with each hash, so raising ITERATIONS later still
lets older hashes verify. needs_rehash() says when a stored value should be
replaced with a new hash, which the sign-in code does after a successful sign-in.

Accounts created before this have an unsalted SHA-256 hex digest stored instead.
verify_password() still accepts those, and needs_rehash() is true for them.
"""
import base64
import binascii
import hashlib
import hmac
import re
import secrets

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000
SALT_BYTES = 16

# A stored value asking for more iterations than this is treated as corrupt, so it
# can't freeze sign-in for minutes.
MAX_ITERATIONS = 10_000_000

# Checked only when an account is created, so accounts made before the rule still sign in.
MIN_LENGTH = 8

_HASH_BYTES = hashlib.sha256().digest_size
_ITERATIONS_FORMAT = re.compile(r"[1-9][0-9]{0,9}")   # bounded, so int() never meets a huge number
_LEGACY_FORMAT = re.compile(r"[0-9a-fA-F]{64}")


def hash_password(password):
    """Return a salted hash of `password`, in the stored format described above."""
    salt = secrets.token_bytes(SALT_BYTES)
    digest = _pbkdf2(password, salt, ITERATIONS)
    return f"{ALGORITHM}${ITERATIONS}${_encode(salt)}${_encode(digest)}"


def verify_password(password, stored):
    """True if `password` matches the stored value. A corrupt or unrecognised stored value never matches."""
    stored = _as_text(stored)
    if stored is None:
        return False
    if is_legacy_hash(stored):
        digest = hashlib.sha256(password.encode("utf-8")).hexdigest()
        return hmac.compare_digest(digest, stored.lower())
    parsed = _parse(stored)
    if parsed is None:
        return False
    iterations, salt, expected = parsed
    return hmac.compare_digest(_pbkdf2(password, salt, iterations), expected)


def reject_unknown_user(password):
    """Return False, after taking as long as checking a real password.

    Used when the username doesn't exist, so the time sign-in takes doesn't reveal which usernames do.
    """
    _pbkdf2(password, bytes(SALT_BYTES), ITERATIONS)
    return False


def needs_rehash(stored):
    """True if the stored value should be replaced with a new hash_password() result.

    That is the case for old unsalted hashes and for hashes made with fewer iterations or
    a shorter salt than now.
    """
    parsed = _parse(_as_text(stored))
    if parsed is None:
        return True
    iterations, salt, _ = parsed
    return iterations < ITERATIONS or len(salt) < SALT_BYTES


def is_legacy_hash(stored):
    """True if `stored` is an unsalted SHA-256 hex digest, as accounts used to be stored."""
    stored = _as_text(stored)
    return stored is not None and _LEGACY_FORMAT.fullmatch(stored) is not None


def _pbkdf2(password, salt, iterations):
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)


def _parse(stored):
    """Return (iterations, salt, hash) from a stored value, or None if it isn't a valid one."""
    if stored is None:
        return None
    parts = stored.split("$")
    if len(parts) != 4 or parts[0] != ALGORITHM:
        return None
    _, iterations, salt, digest = parts
    if not _ITERATIONS_FORMAT.fullmatch(iterations) or int(iterations) > MAX_ITERATIONS:
        return None
    salt, digest = _decode(salt), _decode(digest)
    if not salt or digest is None or len(digest) != _HASH_BYTES:
        return None
    return int(iterations), salt, digest


def _as_text(stored):
    """The stored value as a str, or None if it can't be one. MySQL may return bytes for some column types."""
    if isinstance(stored, (bytes, bytearray)):
        try:
            return bytes(stored).decode("ascii")
        except UnicodeDecodeError:
            return None
    return stored if isinstance(stored, str) else None


def _encode(data):
    return base64.b64encode(data).decode("ascii")


def _decode(text):
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError):
        return None
