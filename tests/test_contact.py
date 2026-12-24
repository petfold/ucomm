"""Out-of-band contact exchange tests (M1)."""

from dataclasses import replace

import pytest
from swarmfs.signer import Signer

from ucomm import ContactCard, address_of, make_contact_card, sign_envelope, verify_contact_card
from ucomm.contact import _card_bytes
from ucomm.envelope import Envelope, EventKind

ALICE_KEY = Signer("11" * 32)
BOB_KEY = Signer("22" * 32)


def test_make_and_verify_contact_card():
    card = make_contact_card(ALICE_KEY)
    assert card.address == address_of(ALICE_KEY)
    assert verify_contact_card(card)


def test_tampered_address_fails_verification():
    card = make_contact_card(ALICE_KEY)
    forged = replace(card, address=address_of(BOB_KEY))
    assert not verify_contact_card(forged)


def test_tampered_signature_fails_verification():
    card = make_contact_card(ALICE_KEY)
    forged = replace(card, sig="00" * 65)
    assert not verify_contact_card(forged)


def test_garbage_signature_rejected_not_raised():
    card = ContactCard(address=address_of(ALICE_KEY), sig="not-hex")
    assert not verify_contact_card(card)


def test_to_str_from_str_round_trips():
    card = make_contact_card(ALICE_KEY)
    restored = ContactCard.from_str(card.to_str())
    assert restored == card
    assert verify_contact_card(restored)


def test_from_str_rejects_wrong_prefix():
    with pytest.raises(ValueError):
        ContactCard.from_str("not-a-contact-card")


def test_from_str_rejects_missing_separator():
    with pytest.raises(ValueError):
        ContactCard.from_str("ucomm-contact-v1:justanaddress")


def test_envelope_signature_cannot_be_replayed_as_a_contact_card():
    # Domain separation: signing a real envelope must not produce something
    # that also verifies as a contact card for the same address.
    alice = address_of(ALICE_KEY)
    env = sign_envelope(
        Envelope(channel="ch", author=alice, seq=1, kind=EventKind.MESSAGE), ALICE_KEY
    )
    forged_card = ContactCard(address=alice, sig=env.sig)
    assert not verify_contact_card(forged_card)


def test_contact_card_cannot_be_replayed_as_an_envelope_signature():
    from ucomm.signing import verify_envelope

    alice = address_of(ALICE_KEY)
    card = make_contact_card(ALICE_KEY)
    forged_env = replace(
        Envelope(channel="ch", author=alice, seq=1, kind=EventKind.MESSAGE), sig=card.sig
    )
    assert not verify_envelope(forged_env)


# Made with swarm-bee 1.1.0 (see tests/test_signing.py). A card handed out
# then must still read and verify, and the same key must still make it.
ALICE_CARD = (
    "ucomm-contact-v1:19e7e376e7c213b7e7e7e46cc70a5dd086daff2a:"
    "5a7b223c1fade2226d8d430a7ae8155ff1bb7854a7650909461c7c1ccba89d3f"
    "41e95ec02e06217030fed3c65552b39b668c0f64ddac802056f540fc61fc795d"
    "1c"
)


def test_contact_card_is_the_pinned_one():
    assert verify_contact_card(ContactCard.from_str(ALICE_CARD))
    assert make_contact_card(ALICE_KEY).to_str() == ALICE_CARD


def test_a_respelt_card_does_not_verify():
    """A card has one spelling, as an envelope has (tests/test_signing.py).
    Until December 2026 each of these verified."""
    card = ContactCard.from_str(ALICE_CARD)
    assert card.sig.endswith("1c")
    respelt_sigs = ["0x" + card.sig, card.sig.upper(), " " + card.sig + " ",
                    card.sig[:-2] + "01"]  # v as 1, which says the same as 28
    for sig in respelt_sigs:
        assert not verify_contact_card(replace(card, sig=sig))
    # the holder of the key attests its own address in another spelling
    for address in ("0x" + card.address, card.address.upper()):
        sig = ALICE_KEY.sign(_card_bytes(address)).hex()
        assert not verify_contact_card(ContactCard(address=address, sig=sig))
    assert verify_contact_card(card)
