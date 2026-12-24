"""Envelope signing and verification (M1: real signatures over device keys).

Uses `swarmfs.signer` rather than inventing a second crypto scheme:
secp256k1 with the Ethereum signed-message digest, the same scheme Bee
verifies SOC and feed signatures against. The cryptography itself is
libsecp256k1's, reached through `coincurve` (swarmfs's `feeds` extra).
recordstore's feed pointer signs through the same module, so a device key
doubles as a feed signer with no translation layer -- exactly what "author
logs on feeds" (ROADMAP.md milestone M1) needs.

Until December 2026 the signer was the `swarm-bee` package. Addresses and
signatures are byte-identical (tests/test_signing.py pins both), so an
envelope signed then verifies now.

`PubKey` in this codebase (see `ucomm.envelope`) is the signer's
Ethereum-style *address* (`Signer.address_hex`), not a raw public key.
Recoverable ECDSA signatures make that sufficient to verify: Bee identifies
SOC/feed owners the same way, by address alone.
"""

from __future__ import annotations

from dataclasses import replace

from swarmfs.signer import Signer, verify

from .encoding import canonical_bytes, to_jsonable
from .envelope import Envelope, PubKey

ADDRESS_LENGTH = 20
SIGNATURE_LENGTH = 65


class InvalidSignature(ValueError):
    """An envelope's `sig` does not verify against its claimed `author`."""


def hex_bytes(s: str, length: int) -> bytes | None:
    """`s` decoded from hex, or None unless it encodes exactly `length` bytes.

    Reads what this module has always read: a leading ``0x`` is allowed, the
    letters may be of either case, and `bytes.fromhex` skips ASCII
    whitespace. What `sign_envelope` and `address_of` write is lower case
    with no prefix.
    """
    if s.startswith(("0x", "0X")):
        s = s[2:]
    if len(s) % 2:
        return None
    try:
        raw = bytes.fromhex(s)
    except ValueError:
        return None
    return raw if len(raw) == length else None


def address_of(key: Signer) -> PubKey:
    """The signer identity (`Envelope.author`) for `key`: its address, hex."""
    address: PubKey = key.address_hex
    return address


def _unsigned_bytes(env: Envelope) -> bytes:
    """Canonical bytes of `env` with `sig` blanked -- what gets signed."""
    return canonical_bytes(to_jsonable(replace(env, sig="")))


def sign_envelope(env: Envelope, key: Signer) -> Envelope:
    """Return a copy of `env` with `sig` set.

    `env.author` must already equal `address_of(key)` -- signing attaches a
    signature to a claimed identity, it does not assign one.
    """
    expected = address_of(key)
    if env.author != expected:
        raise ValueError(
            f"key's address {expected!r} does not match env.author {env.author!r}"
        )
    unsigned = replace(env, sig="")
    signature: bytes = key.sign(_unsigned_bytes(unsigned))
    return replace(unsigned, sig=signature.hex())


def verify_envelope(env: Envelope) -> bool:
    """True iff `env.sig` is a valid signature over `env` (sig blanked) by `env.author`."""
    if not env.sig:
        return False
    signature = hex_bytes(env.sig, SIGNATURE_LENGTH)
    expected = hex_bytes(env.author, ADDRESS_LENGTH)
    if signature is None or expected is None:
        return False
    verified: bool = verify(signature, _unsigned_bytes(env), expected)
    return verified
