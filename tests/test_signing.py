"""Envelope signing and verification tests (M1: real signatures)."""

from dataclasses import replace

import pytest
from swarmfs.signer import Signer

from ucomm import Envelope, EventKind, address_of, sign_envelope, verify_envelope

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
