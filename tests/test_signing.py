"""Envelope signing and verification tests (M1: real signatures)."""

from dataclasses import replace

import pytest
from swarmfs.signer import Signer, verify

from ucomm import Envelope, EventKind, address_of, sign_envelope, verify_envelope
from ucomm.signing import _unsigned_bytes, hex_bytes

CHANNEL = "ch"

ALICE_KEY = Signer("11" * 32)
BOB_KEY = Signer("22" * 32)


def _unsigned(author: str, seq: int = 1) -> Envelope:
    return Envelope(channel=CHANNEL, author=author, seq=seq, kind=EventKind.MESSAGE,
                     inline=b"hello")


def test_sign_then_verify_round_trips():
    alice = address_of(ALICE_KEY)
    env = sign_envelope(_unsigned(alice), ALICE_KEY)
    assert env.sig != ""
    assert verify_envelope(env)


def test_unsigned_envelope_fails_verification():
    alice = address_of(ALICE_KEY)
    assert not verify_envelope(_unsigned(alice))


def test_signature_does_not_verify_under_wrong_author():
    alice = address_of(ALICE_KEY)
    bob = address_of(BOB_KEY)
    env = sign_envelope(_unsigned(alice), ALICE_KEY)
    forged = replace(env, author=bob)
    assert not verify_envelope(forged)


def test_tampering_with_signed_content_invalidates_signature():
    alice = address_of(ALICE_KEY)
    env = sign_envelope(_unsigned(alice), ALICE_KEY)
    tampered = replace(env, inline=b"goodbye")
    assert not verify_envelope(tampered)


def test_sign_rejects_mismatched_author():
    bob = address_of(BOB_KEY)
    with pytest.raises(ValueError):
        sign_envelope(_unsigned(bob), ALICE_KEY)


def test_address_of_is_stable_and_key_specific():
    assert address_of(ALICE_KEY) == address_of(ALICE_KEY)
    assert address_of(ALICE_KEY) != address_of(BOB_KEY)


def test_verify_rejects_garbage_signature():
    alice = address_of(ALICE_KEY)
    garbage = replace(_unsigned(alice), sig="not-hex")
    assert not verify_envelope(garbage)


# Made with swarm-bee 1.1.0, the library ucomm signed with until December
# 2026. These must not change: an author is known by this address, a feed's
# topic contains it, and logs already written carry signatures like this one.
ALICE_ADDRESS = "19e7e376e7c213b7e7e7e46cc70a5dd086daff2a"
ALICE_HELLO_SIG = (
    "f490af3afac2e99c741c8f9481ec6a6c756aef2faa00ed0c6c10f3dd9258f055"
    "01f6b72a4f007e6813fefc7d762a33b7dcb67522392364ea9b7c8f1b7416c570"
    "1b"
)


def test_address_and_signature_are_the_pinned_ones():
    assert address_of(ALICE_KEY) == ALICE_ADDRESS
    stored = replace(_unsigned(ALICE_ADDRESS), sig=ALICE_HELLO_SIG)
    assert verify_envelope(stored)
    assert sign_envelope(_unsigned(ALICE_ADDRESS), ALICE_KEY) == stored


# One signed envelope has one spelling. An event's hash covers `sig`, so each
# respelling that verified would be a second event, made by somebody who never
# held the key. Until December 2026 every one of these verified.
SECP256K1_ORDER = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141


def _respellings(sig: str) -> dict[str, str]:
    r, s, v = sig[:64], sig[64:128], sig[128:]
    other_v = {"1b": "1c", "1c": "1b"}[v]
    high_s = format(SECP256K1_ORDER - int(s, 16), "064x")
    as_0_or_1 = {"1b": "00", "1c": "01"}
    return {
        "0x in front": "0x" + sig,
        "0X in front": "0X" + sig,
        "upper case": sig.upper(),
        "mixed case": sig[:64].upper() + sig[64:],
        "two spaces inside": sig[:10] + "  " + sig[10:],
        "a space at each end": " " + sig + " ",
        "tab and newline at the end": sig + "\t\n",
        "v as 0 or 1": r + s + as_0_or_1[v],
        "the high-s twin": r + high_s + other_v,
        "the high-s twin, v as 0 or 1": r + high_s + as_0_or_1[other_v],
    }


def _read_loosely(sig: str) -> bytes:
    """The bytes of `sig` as ucomm read them until December 2026."""
    return bytes.fromhex(sig[2:] if sig[:2] in ("0x", "0X") else sig)


@pytest.mark.parametrize("respelling", list(_respellings(ALICE_HELLO_SIG)))
def test_a_respelt_signature_does_not_verify(respelling):
    stored = replace(_unsigned(ALICE_ADDRESS), sig=ALICE_HELLO_SIG)
    respelt = _respellings(ALICE_HELLO_SIG)[respelling]
    assert respelt != ALICE_HELLO_SIG
    # it is the same signature: read loosely, it still names Alice
    assert verify(_read_loosely(respelt), _unsigned_bytes(stored),
                  bytes.fromhex(ALICE_ADDRESS))
    assert not verify_envelope(replace(stored, sig=respelt))
    assert verify_envelope(stored)


@pytest.mark.parametrize("respelt", ["0x" + ALICE_ADDRESS, ALICE_ADDRESS.upper(),
                                     " " + ALICE_ADDRESS + " "])
def test_a_key_cannot_sign_under_a_respelt_address(respelt):
    """It would give one key a second name. `sign_envelope` refuses, so the
    holder of the key signs the bytes directly."""
    assert respelt != ALICE_ADDRESS
    unsigned = _unsigned(respelt)
    sig = ALICE_KEY.sign(_unsigned_bytes(unsigned)).hex()
    assert not verify_envelope(replace(unsigned, sig=sig))


def test_hex_bytes_takes_canonical_hex_of_the_given_length():
    assert hex_bytes("00ff", 2) == b"\x00\xff"
    for other in ("00FF", "0x00ff", "00 ff", " 00ff", "00ff\n", "0g0f",
                  "00", "00ff00", ""):
        assert hex_bytes(other, 2) is None
