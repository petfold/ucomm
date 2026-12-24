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

One signed envelope has one spelling. `sign_envelope` writes `sig` as 130
lower-case hex digits (``r ‖ s ‖ v``, with ``v`` 27 or 28 and the low ``s``
that libsecp256k1 writes), and `address_of` writes an address as 40.
`verify_envelope` takes nothing else, though other spellings would recover
the same signer. An event's hash covers `sig`, so each further spelling that
verified would be a second event, made by somebody who never held the key
(DESIGN.md section 3.2).
"""

from __future__ import annotations

from dataclasses import replace

from swarmfs.signer import Signer, is_canonical, verify

from .encoding import canonical_bytes, to_jsonable
from .envelope import Envelope, PubKey

ADDRESS_LENGTH = 20
SIGNATURE_LENGTH = 65


class InvalidSignature(ValueError):
    """An envelope's `sig` does not verify against its claimed `author`."""


def hex_bytes(s: str, length: int) -> bytes | None:
    """The `length` bytes that `s` spells in canonical hex, or None.

    Canonical is what `bytes.hex` writes, and so what `sign_envelope` and
    `address_of` write: two lower-case digits for each byte, with nothing
    before, between or after them. A string that merely decodes to `length`
    bytes (a ``0x`` in front, upper case, spaces) gets None.
    """
    try:
        raw = bytes.fromhex(s)
    except (ValueError, TypeError):
        return None
    return raw if len(raw) == length and raw.hex() == s else None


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
    """True iff `env.sig` is `env.author`'s signature over `env` (sig blanked),
    with both spelt the one way this module writes them (module docstring)."""
    if not env.sig:
        return False
    signature = hex_bytes(env.sig, SIGNATURE_LENGTH)
    expected = hex_bytes(env.author, ADDRESS_LENGTH)
    if signature is None or expected is None or not is_canonical(signature):
        return False
    verified: bool = verify(signature, _unsigned_bytes(env), expected)
    return verified
