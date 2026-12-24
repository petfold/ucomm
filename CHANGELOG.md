# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/), and this project adheres to
[Semantic Versioning](https://semver.org/).

Started 2026-09-11, so 0.0.1's entry is written from the git history rather
than recorded at the time. Note that 0.0.1 was uploaded to PyPI directly rather
than by a `v*` tag push, so this repo has no release tags yet — unlike the
sibling projects, where the tag is what publishes.

## [Unreleased]

### Changed

- **Signing goes through `swarmfs.signer`, and `swarm-bee` is no longer a
  dependency.** OntoDAG and recordstore had made this move already, so the
  whole stack now signs through one module, whose cryptography is
  libsecp256k1's (coincurve). Addresses and signatures are byte-identical to
  the ones swarm-bee produced, and the same strings verify. The tests pin an
  address, an envelope signature and a contact card made with swarm-bee
  1.1.0.
- **A key is now a `swarmfs.signer.Signer`** where it was a
  `bee.swarm.keys.PrivateKey`: `sign_envelope`, `address_of`,
  `make_contact_card` and `ChatChannel` take one. Write `Signer("11" * 32)`
  for `PrivateKey.from_hex("11" * 32)`, and `Signer(raw)` for
  `PrivateKey(raw)`. A `Signer` does not hand its secret back, so code that
  called `key.to_hex()` must keep the hex it built the signer from. A
  malformed private key now raises `ValueError`, not a `BeeError`.
- **A signature and an address verify in one spelling only.**
  `verify_envelope` and `verify_contact_card` take what `sign_envelope`,
  `make_contact_card` and `address_of` write: lower-case hex with nothing
  before, between or after the digits, and for a signature `v` as 27 or 28
  and the low `s`. They used to take other spellings of the same signature
  as well: a `0x` in front, upper case, spaces, `v` as 0 or 1, and the
  high-`s` twin. An event's hash covers `sig`, so each of those let anyone
  turn one signed event into a second one that verified. They also took an
  author's address in those spellings, which gave one key several names.
  Everything ucomm has written is in the one spelling, so stored envelopes
  and cards verify as before. Decided on 25 December 2026 (DESIGN.md §3.2).
- **Dependencies:** `swarmfs[feeds]>=0.16.0` replaces `swarm-bee>=1.1,<2`
  (0.13.0 has the signer, 0.16.0 its `is_canonical`), and the floor for
  `recordstore[bee]` rises from 0.13.1 to 0.22.0, the first release that
  reaches Bee without swarm-bee.

## [0.0.1] — 2026-09-10

First PyPI release: universal communicator middleware for Ethereum Swarm
(working title), treating every chat, inbox and feed as one kind of thing.

### Added

- **Daemon core (M2):** directory, dashboard and hints.
- **IMAP bridge (D-5):** the conversion layer — a mail profile and
  email-to-envelope mapping — plus a live fetch loop (`ImapMailbox`).
- **Push/hint delivery interface (D-4)**, deliberately with no backend chosen.
- Test CI and the stack-wide `[test]` extra; `recordstore` unpinned.
- PyPI keywords, project URLs, and README badges.

### Changed

- **Relicensed from GPL-3.0-or-later to BSD-3-Clause**, matching the rest of
  the stack.
- Documentation: `USER_GUIDE.md` gained an introduction, a motivation and a
  milestone-by-milestone overview, with real output shown for the live Bee
  test; `DESIGN.md`/`ROADMAP.md` split call from broadcast and deferred
  broadcast; `RECOMMENDATION.md` points truth-vs-projection at ontodag's
  `PROJECTIONS.md`.
- Conventions stated explicitly: no hand-rolled crypto or parsing, and
  invariant 7 — no silent permanent dependencies.
