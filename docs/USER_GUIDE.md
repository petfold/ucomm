# ucomm user guide

## Introduction

Welcome. This is a tutorial, not just a reference — it starts with *why*
`ucomm` exists and what it's trying to become, then walks through what's
actually built today, one runnable example at a time. Every code block from
"Prerequisites" onward has actually been executed against the current
code; the outputs shown are real, just trimmed where a hash would otherwise
take up a full line.

By the end you'll have: installed the project, built a channel and signed
your own envelopes, run a real two-party chat with receipts, seen the
attention/policy engine grade an invitation, aggregated several channels
into one dashboard, and (optionally) written to and read from a real Swarm
feed. If you want the full architectural reasoning rather than the guided
tour, read `docs/DESIGN.md` and `docs/ATTENTION.md` directly — this guide
stays deliberately narrower than those.

## Motivation

Every communication app — chat, email, calls, live streams, forums, social
feeds — does the same thing: it moves some kind of media from one or more
people to one or more people, subject to some policy on who gets to
interrupt whom. The differences between them (are you online right now or
reading this later? is it just you two or a whole group? is it stored
forever or does it vanish? can anyone join or only people you invite?)
reduce to a handful of parameters, not to different principles. And yet
almost every app on the market rebuilds the same primitives from scratch —
its own message log, its own invite system, its own notification settings —
and ships them as a silo that doesn't talk to anything else.

Two pieces of prior art shaped how `ucomm` responds to that:

- **Nostr** shows the minimal-kernel bet actually works: one tiny
  signed-event schema plus a few "kinds" produced chat, social feeds,
  marketplaces, and publishing, without redesigning the substrate for each.
  Its real weaknesses — relay centralization, no storage guarantees,
  free-to-send spam — are exactly what Ethereum Swarm's storage incentives
  and postage economics are built to fix.
- **XMPP** is the cautionary tale in the other direction: an extensible
  core whose extensions (XEPs) fragmented until interoperability between
  clients became nominal at best. `ucomm`'s defense is a kernel small
  enough to fit on a page, plus a small set of *blessed profiles* — named,
  tested parameter bundles apps claim instead of inventing free-form
  combinations (the "anti-XMPP rule").

The other half of the motivation is about attention, not just content.
Every app today conflates "here is a message" with "you should be
interrupted right now" — which is exactly why notification fatigue and
per-app do-not-disturb settings that don't talk to each other are
universal complaints. `ucomm` splits these into two planes on purpose: a
**content plane** (the message itself, who sent it, what channel it's on)
and a **control plane** (a request for your attention, which is always
just *advisory*). The guiding principle, load-bearing throughout the whole
design, is **receiver sovereignty**: a sender can claim their message is
important and urgent, but only *your* local policy — running on your own
device, over signals only you control — decides whether it actually rings,
buzzes, badges quietly, or gets filed away unseen. No protocol message can
force a notification. That one rule is what makes a genuinely *universal*
inbox possible: one policy engine, consistently applied, instead of N
apps each deciding for you in incompatible ways.

## Project overview: what's built, what's planned

`ucomm` is being built in milestones (the full breakdown, with issue-level
detail, lives in `../ROADMAP.md`). This guide only demonstrates what's
**done** — nothing below is aspirational — but it's worth seeing the whole
arc so "done" reads in context rather than as the entire ambition:

- **M0 — channel kernel & attention algebra.** **Done.** The envelope/
  genesis schema, canonical byte encoding, deterministic causal-DAG merge,
  and the priority/policy engine (Attila Lendvai's importance × urgency ×
  ceilings × thresholds model) — all pure, in-memory, fully tested offline.
- **M1 — known-contact channels over Swarm.** **Done.** Real secp256k1
  signing, a working two-party/group chat profile, synced read-state
  receipts, out-of-band contact exchange, and real Swarm feed I/O —
  confirmed against a live Bee node, not just designed on paper.
- **M2 — notification daemon & universal inbox.** **In progress.** A
  private channel directory, a graded active/obsolete dashboard (computed
  fresh on demand, never stored), read-state aggregated across every
  channel, a push/hint-delivery interface, and the IMAP bridge's
  conversion layer (email → envelopes, no live mailbox yet) are done.
  Still open: an actual hint-delivery backend (deliberately not chosen
  yet — see DESIGN.md §5 and CLAUDE.md invariant 7), IMAP's live fetch
  loop, and the Nostr bridge — the pieces that turn this into a real
  "attention firewall" unifying inboxes that exist today.
- **M3 — rendezvous & spam economics.** **Planned, not started.** GSOC
  mailboxes for unsolicited first contact (pending Swarm's own GSOC
  pub/sub work), postage-floor spam defense, attention bonds on Gnosis
  Chain, local reputation, RLN evaluation.
- **M4 — interactive media & recommendation (stage 1–2).** **Planned, not
  started.** A WebRTC signaling profile for calls (a call is just an
  invitation with interactivity≈100 and a — possibly infinite — relevance
  window), local embedding-based content recommendations, a personal
  taste-history importer.
- **M5 — recommendation (stage 3–4).** **Planned, not started.** Open-graph
  ingestion via the bridges built in M2 (every inbox adapter doubles as a
  taste-signal source), native privacy-preserving collaborative filtering
  once there's a user base whose signals are worth aggregating.

The rest of this guide is the hands-on part: sections 1–10 cover the
kernel, signing, and the chat profile (M0/M1); sections 11–13 cover the
daemon core and the IMAP bridge built so far (M2); section 14 is contact
exchange; sections 15–16 cover persistence, the second of which is the one
part that touches a real network; sections 17–18 cover the dev workflow
and where to read next.

## 1. Prerequisites

- Python ≥ 3.11
- `git`
- Internet access to PyPI, to install two small published dependencies
  (`recordstore`, `swarmfs`) — both are real packages this project depends
  on, not local-only tools.
- Nothing else is required for anything in sections 2–15 below: no Swarm
  node, no funds, no network calls except the one-time `pip install`.
  Section 16 (real Swarm feed I/O) is the one part that needs a live Bee
  node and, to *write*, a funded postage batch — that section explains
  exactly what that means before you touch it.

## 2. Install

```bash
git clone https://github.com/petfold/ucomm.git
cd ucomm
python3 -m venv .venv
source .venv/bin/activate        # .venv\Scripts\activate on Windows
pip install -e ".[test]"
```

This installs `ucomm` itself in editable mode, its runtime dependencies
(`recordstore` with its `bee` extra, `swarmfs` with its `feeds` extra,
`imapclient`), and the dev tools (`pytest`, `hypothesis`, `mypy`, `ruff`).

## 3. Verify the install

```bash
pytest -q
```

Expected: all tests pass except one skip —

```
.......s................................................................ [ 69%]
................................                                         [100%]
103 passed, 1 skipped in 1.8s
```

The skip is `tests/test_bee_live.py`, which only runs against a real Bee
node (section 16). Everything else is fully offline.

Two more checks worth knowing about, both clean on a fresh checkout:

```bash
mypy src        # strict type checking
ruff check src tests   # linting
```

## 4. Concepts in 60 seconds

- A **channel** is a set of per-author append-only logs, a merge rule, and
  a parameter vector fixed at creation (the **genesis** record). The
  genesis's hash *is* the channel's id.
- Every event on a channel — a message, an invitation, a receipt — is one
  **envelope**: `channel`, `author`, `seq`, `kind`, optional `refs` (causal
  parents), a payload, and a `sig`.
- **Receiver sovereignty**: anything a sender declares (priority, offsets,
  importance) is advisory. The receiver's local policy engine is the only
  authority over what actually interrupts them.
- A **profile** (like "chat") is a named, tested bundle of genesis
  parameters — apps claim a profile instead of inventing free-form
  parameter combinations.

With that, here's all of it working.

## 5. Build a channel: genesis and ChannelId

```python
from ucomm.envelope import (
    Genesis, GenesisError, Membership, MediaKind, Persistence, Privacy,
    Ordering, WritePolicy,
)

genesis = Genesis(
    membership=Membership.INVITE,
    media=(MediaKind.TEXT,),
    persistence=Persistence.PERMANENT,
    privacy=Privacy.E2EE,
    ordering=Ordering.CAUSAL_DAG,
    write_policy=WritePolicy.MEMBERS,
    profile="chat",
    nonce="alice-and-bob-2026-07-26",   # anything unique to this channel
)
channel_id = genesis.channel_id()
print(channel_id)
# cba7a8744da9c4f0ac9e6d0400877ceb7d582f163955597fc755b40faa39c6f7
```

`channel_id()` validates the genesis before hashing it, so a malformed one
never gets an id:

```python
Genesis(
    membership=Membership.INVITE, media=(), persistence=Persistence.PERMANENT,
    privacy=Privacy.E2EE, ordering=Ordering.CAUSAL_DAG,
    write_policy=WritePolicy.MEMBERS, nonce="x",
).channel_id()
# raises GenesisError: media must declare at least one kind
```

The `nonce` is what makes two channels with an otherwise-identical
parameter vector distinct — always give it something unique (a random
string, a timestamp, whatever). Two calls with the same nonce and fields
produce the same `channel_id`; that's the point — it's a pure function of
the genesis's content, not a random UUID.

**Disappearing messages, Signal-style:** `persistence=EPHEMERAL` is a
category (crypto-shredding happens on *some* schedule); pair it with
`ephemeral_ttl_seconds` to make that schedule an actual configurable
duration, set per channel like every other genesis parameter:

```python
ephemeral_genesis = Genesis(
    membership=Membership.INVITE, media=(MediaKind.TEXT,),
    persistence=Persistence.EPHEMERAL, privacy=Privacy.E2EE,
    ordering=Ordering.CAUSAL_DAG, write_policy=WritePolicy.MEMBERS,
    ephemeral_ttl_seconds=86400,   # one day
    nonce="ephemeral-example",
)
ephemeral_genesis.channel_id()   # validates fine

Genesis(
    membership=Membership.INVITE, media=(MediaKind.TEXT,),
    persistence=Persistence.PERMANENT, privacy=Privacy.E2EE,
    ordering=Ordering.CAUSAL_DAG, write_policy=WritePolicy.MEMBERS,
    ephemeral_ttl_seconds=86400, nonce="y",
).channel_id()
# raises GenesisError: ephemeral_ttl_seconds only applies to ephemeral persistence
```

Same caveat as ever with "ephemeral" on an immutable, replicated network
(DESIGN.md §8): this is a schedule for *key destruction*, not a promise
that data is deleted — ciphertext persists while stamps are funded either way.

## 6. Envelopes and content hashing

```python
from ucomm.envelope import Envelope, EventKind

env = Envelope(
    channel=channel_id, author="placeholder", seq=1,
    kind=EventKind.MESSAGE, inline=b"hello",
)
print(env.event_hash())
# b15043233bdd9ea88d402ebdd78817b70199fe0a271e6033971d6d4aff33f362
```

`event_hash()` and `channel_id()` both go through `ucomm.encoding`'s
canonical byte encoding (sorted keys, compact separators — matching
`recordstore`'s format), so equal content always hashes identically
regardless of field order or which process computed it.

## 7. Real signing

`author` above was a placeholder — in practice it's an address derived
from a real secp256k1 key, and every envelope is actually signed:

```python
from swarmfs.signer import Signer
from ucomm.signing import address_of, sign_envelope, verify_envelope
from dataclasses import replace

alice_key = Signer("11" * 32)   # never hardcode a real key like this!
alice = address_of(alice_key)
print(alice)
# 19e7e376e7c213b7e7e7e46cc70a5dd086daff2a

unsigned = Envelope(
    channel=channel_id, author=alice, seq=1,
    kind=EventKind.MESSAGE, inline=b"hi bob",
)
signed = sign_envelope(unsigned, alice_key)
print(verify_envelope(signed))
# True

tampered = replace(signed, inline=b"hi mallory")
print(verify_envelope(tampered))
# False
```

This is secp256k1 with the same Ethereum signed-message digest Bee itself
verifies SOC/feed signatures against (via the `swarmfs` package) — not a
second, ucomm-specific crypto scheme. `author`/`PubKey` is the signer's
*address*, not a raw public key; recoverable ECDSA signatures make that
enough to verify.

A signature and an address each have one spelling: lower-case hex, with no
`0x` in front and no spaces. `sign_envelope` and `address_of` write that
spelling, and `verify_envelope` takes no other. So write an address copied
from a wallet in lower case and without its `0x` before you compare it with
an envelope's `author`.

In a real app, generate keys randomly and keep them secret:

```python
import os
from swarmfs.signer import Signer

my_key = Signer(os.urandom(32))
```

## 8. Per-author logs and deterministic merge

```python
from ucomm.log import AuthorLog, merge_causal

log = AuthorLog()
log.append(signed)
print(len(log))
# 1

merged = merge_causal(list(log))
```

`merge_causal` topologically sorts events by their `refs` (causal parents),
breaking ties between concurrent events by hash order — so two readers who
have collected the same set of events always converge on the same order,
no matter what order they received them in or how many times an event was
delivered twice.

## 9. The chat profile, end to end

This is the flagship demo: a real two-party chat, with real signing, real
verification on every read, and synced read-state receipts — no network
involved yet (that's section 16).

```python
from ucomm.profiles.chat import ChatChannel, chat_genesis

bob_key = Signer("22" * 32)
bob = address_of(bob_key)

chat_gen = chat_genesis(nonce="alice-and-bob-2026-07-26")
channel = ChatChannel(chat_gen, keys=(alice_key, bob_key))

channel.send(alice, "hey bob, are we still on for tomorrow?")
channel.send(bob, "yep! what time works for you?")
last = channel.send(alice, "how about 3pm?")
channel.mark_read(bob, last)

for msg in channel.messages():
    who = "alice" if msg.author == alice else "bob"
    print(f"{who}: {msg.inline.decode()}")
# alice: hey bob, are we still on for tomorrow?
# bob: yep! what time works for you?
# alice: how about 3pm?

print(channel.read_state())
# {'1563915e...': '9c168a15...'}   # bob's address -> the last event he's read
```

A few things worth noticing:

- `ChatChannel` takes real `Signer`s, not bare address strings. Every
  `send()` signs; `messages()` verifies every event before returning
  anything, and raises `InvalidSignature` if any event has been tampered
  with — integrity isn't assumed, it's checked on every read.
- `chat_genesis()` builds a genesis that's guaranteed to pass
  `validate_chat_genesis()` — the conformance check for the chat profile
  row (permanent, E2EE, causal-DAG, standing invitation). Constructing a
  `Genesis` by hand with the wrong parameters and trying to use it as a
  `ChatChannel` raises `GenesisError` before anything is sent.
- `mark_read` writes a `RECEIPT` envelope on the *same* causal chain as
  messages, but `messages()` filters to `MESSAGE` kind only — receipts
  never show up as chat content, only in `read_state()`.
- Everything here lives in an in-process `AuthorLog` per member. Section
  15 shows the same shape of object (`RecordStoreAuthorLog`) persisted,
  and section 16 shows it backed by a real Swarm feed.

## 10. The attention / policy engine

Separately from any channel, `ucomm.attention` decides how loudly an
*invitation* (an envelope carrying an `AttentionClaim`) should interrupt
you, given your own local policy — never the sender's say-so.

```python
from ucomm.attention import PolicyState, SenderContext, decide, Intensity
from ucomm.envelope import AttentionClaim, TimeWindow

NOW = 1_000_000.0
policy = PolicyState(threshold=20)
known = SenderContext(known_contact=True)

smoke_from_house = Envelope(
    channel=channel_id, author=alice, seq=1, kind=EventKind.INVITATION,
    attention=AttentionClaim(
        importance=30, urgency=30,
        relevance=TimeWindow(start=NOW - 10, end=NOW + 3600),
    ),
)
print(decide(smoke_from_house, known, policy, NOW))
# Decision(intensity=<Intensity.FULL: 3>, effective_priority=40, residual=20, ceiling_applied=40)

tennis_schedule = Envelope(
    channel=channel_id, author=alice, seq=2, kind=EventKind.INVITATION,
    attention=AttentionClaim(
        importance=2, urgency=2,
        relevance=TimeWindow(start=NOW - 10, end=NOW + 3600),
    ),
)
print(decide(tennis_schedule, known, policy, NOW))
# Decision(intensity=<Intensity.FILED: 0>, effective_priority=4, residual=-16, ceiling_applied=40)
```

Both examples come straight from Attila Lendvai's canonical cases
(`docs/ATTENTION.md`): urgent-and-important breaks through, low-and-low gets
silently filed to a dashboard history with no interruption at all. `decide`
is a pure function of `(envelope, sender context, policy state, clock)` —
same inputs, same `Decision`, always; all the mutable state (ceilings,
offsets, thresholds) lives in `PolicyState`, which you own.

## 11. The channel directory and graded dashboard (M2)

`decide()` grades one invitation at a time. The **daemon** (M2, in
progress) rolls that up across every channel you're in into one graded
view — active requests ordered by priority, plus an obsolete timeline for
ones whose relevance window has passed. Reusing the two invitations from
section 10:

```python
from ucomm.daemon import ChannelDirectory, DirectoryEntry, build_dashboard

directory = ChannelDirectory()
directory.add(DirectoryEntry(channel=channel_id))

channel_events = {channel_id: [smoke_from_house, tennis_schedule]}
dashboard = build_dashboard(directory, channel_events, policy, {alice: known}, NOW)

for item in dashboard.active:
    print(item.decision.intensity.name, item.decision.effective_priority)
# FULL 40
# FILED 4
print(dashboard.obsolete)
# ()
```

Both show up in `active` — even the `FILED` one, since it's still within
its relevance window, just not loud about it (DESIGN.md §10: the dashboard
includes sub-threshold requests, silently filed, not just the noisy ones).

Muting is a large negative `channel_offset` on the directory entry, not a
separate on/off flag — it suppresses without making anything obsolete:

```python
muted_directory = ChannelDirectory()
muted_directory.add(DirectoryEntry(channel=channel_id, channel_offset=-100))
muted_policy = PolicyState(threshold=20, channel_offsets=muted_directory.channel_offsets)
muted_dashboard = build_dashboard(muted_directory, channel_events, muted_policy, {alice: known}, NOW)
print([item.decision.intensity.name for item in muted_dashboard.active])
# ['FILED', 'FILED']
print(len(muted_dashboard.active), len(muted_dashboard.obsolete))
# 2 0
```

And relevance expiry is checked directly, not inferred from `decide()`'s
internal encoding — an expired invitation moves to `obsolete`, never
interrupting on its way out:

```python
expired = Envelope(
    channel=channel_id, author=alice, seq=3, kind=EventKind.INVITATION,
    attention=AttentionClaim(importance=5, urgency=25,
                             relevance=TimeWindow(start=NOW - 7200, end=NOW - 1)),
)
channel_events[channel_id].append(expired)
dashboard2 = build_dashboard(directory, channel_events, policy, {alice: known}, NOW)
print(len(dashboard2.active), len(dashboard2.obsolete))
# 2 1
```

Two things worth knowing about `build_dashboard`: it's a **projection, not
authoritative state** — call it fresh whenever you need it; never persist
or sync the result (this is the resolution to DESIGN.md §12's open
question, and follows the same discipline `decide()`'s own output already
does). And the `ChannelDirectory` itself is the opposite — it's the one
piece of daemon state that *is* authoritative, since it's curated by you,
not derivable from anything else.

## 12. Read-state aggregation and push hints (M2)

`ChatChannel.read_state()` (section 9) gives you one channel's read state.
The daemon needs it across *every* channel in your directory, regardless
of profile — possible because a `RECEIPT`'s meaning (acknowledged event
hash, as `inline`) is a kernel convention (`ucomm.log.read_state`), not a
chat-profile one:

```python
from ucomm.daemon import directory_read_state

receipt = Envelope(channel=channel_id, author=alice, seq=10, kind=EventKind.RECEIPT,
                    inline=smoke_from_house.event_hash().encode("ascii"))
read_events = {channel_id: [receipt]}
print(directory_read_state(directory, read_events))
# {'529e0430...': {'19e7e376...': '680b6327...'}}
```

One entry per channel in the directory, each mapping author → the latest
event they've acknowledged — with a real directory (many channels) this is
one call that tells you what's unread everywhere, not N per-channel calls.

Separately, `ucomm.hints` is the interface for push/hint delivery — "channel
X changed, maybe look sooner" — deliberately with no real backend chosen
yet (CLAUDE.md invariant 7; DESIGN.md §5 weighs the candidates: Bee-native
PSS, native GSOC pub/sub, Waku, an off-Swarm relay). The whole interface:

```python
from ucomm.hints import InMemoryHints

hints = InMemoryHints()
hints.publish(channel_id)
hints.publish(channel_id)   # repeats collapse -- a hint carries no
                            # information beyond "something happened here"
print(hints.poll())
# ['529e0430...']
print(hints.poll())
# []
```

Nothing above — `build_dashboard`, `directory_read_state`, the chat
profile — ever consults a `HintSource`. That's deliberate: a hint is a
pure optimization for *how soon* you notice something, never something
correctness depends on. Polling directly, with `InMemoryHints` publishing
nothing to poll, is already a complete, legitimate way to run all of this —
not a degraded fallback while waiting for a "real" backend.

## 13. Bridging in existing inboxes: the IMAP conversion layer (M2)

The "attention firewall" pitch (DESIGN.md §10) only works if inboxes you
already have — not just native ucomm channels — feed into the same
dashboard. **Bridges** are the adapters that do that: convert some other
protocol's events into ordinary envelopes, once, so every existing example
above applies to them unchanged.

**What exists today is the conversion layer only** — turning an email you
already have into envelopes. There is no live mailbox connection yet (no
`IMAPClient`, no real IMAP server); that's separate, still-open work. Start
with the profile, same as chat:

```python
from ucomm.profiles.mail import mail_genesis, validate_mail_genesis

mail_gen = mail_genesis(nonce="peter-inbox-2026-07-27")
validate_mail_genesis(mail_gen)
mail_channel = mail_gen.channel_id()
print(mail_channel)
# 62fc4a8d6c18257cb8a31c279311be91aaada8712181708e8c2ff06fa7c40d30
```

Mail's genesis differs from chat's in exactly the way real email does:
open membership, `write_policy=anyone` — no standing accept needed before
someone can reach you, unlike chat's channel-level invitation.

Now convert an actual email (any `email.message.Message` — from a real
mailbox eventually, a synthetic one here) into envelopes:

```python
from email.message import EmailMessage
from ucomm.bridges.imap import bridge_author, envelope_from_email, invitation_for_email
from ucomm.signing import verify_envelope

msg = EmailMessage()
msg["From"] = "newsletter@example.com"
msg["To"] = "peter@example.com"
msg["Subject"] = "Your weekly digest"
msg["Date"] = "Mon, 27 Jul 2026 09:00:00 +0000"
msg.set_content("Here's what happened this week...")

message_env = envelope_from_email(msg, mail_channel, seq=1)
print(message_env.author)
# bridge:imap:b9874e99145d07e2c5ea804f702704c7a775b5e6be72c32cec4e413aa79ed11c
print(message_env.media.mime, "--", message_env.inline.decode().strip())
# text/plain -- Here's what happened this week...
print(verify_envelope(message_env))
# False
```

Two things worth noticing immediately: `bridge_author` is a deterministic
hash of the sender address, prefixed `bridge:imap:` so it can never be
mistaken for a real signing key's address — and `verify_envelope` is
honestly `False`. Bridged envelopes are unsigned on purpose: ucomm can't
vouch for what SMTP/DKIM did or didn't verify about the original sender,
so it doesn't pretend to.

The email also gets a paired invitation — the actual attention request,
`refs`-only pointer to the message, never duplicating its content:

```python
received = 1785142800.0   # the email's own Date header, as unix time
invitation = invitation_for_email(
    msg, mail_channel, seq=2, message_hash=message_env.event_hash(), now=received,
)
print(invitation.refs)
# ('7f2a3ac6e5e7c9f69e872076f949a15c3ae29e9797541583857c6fcc234a1830',)
print(invitation.attention)
# AttentionClaim(importance=5, urgency=5, relevance=TimeWindow(start=1785142800.0, end=1785747600.0), interactivity=0, expected_duration_s=None, collateral=None)
```

`importance=5, urgency=5` is a naive, fixed bridge default — deliberately
so. It's exactly as advisory as any sender's claim ever is (invariant 1):
the receiver's own policy decides how loud this actually is, not the
quality of the bridge's guess.

That's the whole point of building on the same kernel — this invitation
is *just an envelope*, so it drops straight into the dashboard from
section 11 with no bridge-specific code on that side at all:

```python
from ucomm.daemon import ChannelDirectory, DirectoryEntry, build_dashboard
from ucomm.attention import PolicyState, SenderContext

directory = ChannelDirectory()
directory.add(DirectoryEntry(channel=mail_channel, profile="mail"))
channel_events = {mail_channel: [message_env, invitation]}
sender_ctx = {bridge_author("newsletter@example.com"): SenderContext(known_contact=False)}

now = received + 3600   # an hour later
dashboard = build_dashboard(directory, channel_events, PolicyState(threshold=20), sender_ctx, now)
for item in dashboard.active:
    print(item.decision.intensity.name, item.decision.effective_priority)
# FILED 0
```

An unknown sender's modest claim, capped to the stranger ceiling, quietly
filed rather than interrupting — receiver sovereignty working exactly as
intended on bridged content, the same as native content.

**Will this work with a provider like ProtonMail?** Not yet, and not
directly even once the live fetch loop exists — this section only ever
touches an already-fetched `email.message.Message`, nothing connects to a
real mailbox at all right now. When the live IMAP piece is built, Proton
specifically will need **Proton Mail Bridge**: Proton's mail is stored
with zero-access encryption, so there's no plain IMAP endpoint to point a
generic client at directly. Bridge is a small app you run locally that
logs into your Proton account, decrypts mail on your machine, and exposes
a normal local IMAP server (`127.0.0.1`, its own generated credentials —
not your Proton password) that any standard IMAP client, including
ucomm's bridge once it exists, can connect to like an ordinary mailbox.
Worth checking Proton's current plan requirements for Bridge access, since
that's exactly the kind of detail that changes over time.

## 14. Out-of-band contact exchange

Before any channel exists, `ContactCard` lets you hand someone an address
they can verify actually corresponds to a key someone controls — useful
over a transport with no integrity guarantee of its own (paste, email, a
QR code).

```python
from ucomm.contact import make_contact_card, verify_contact_card, ContactCard

card = make_contact_card(alice_key)
print(card.to_str())
# ucomm-contact-v1:19e7e376e7c213b7e7e7e46cc70a5dd086daff2a:5a7b223c...

print(verify_contact_card(card))
# True

# On the receiving end, after pasting/scanning the string back in:
restored = ContactCard.from_str(card.to_str())
print(verify_contact_card(restored))
# True
```

The signature is domain-separated from envelope signing, so a contact card
can never be replayed as an envelope signature or vice versa. It proves
control of the address, not who the person is — matching a name to it is a
local petname decision, never something the card itself asserts.

A card verifies only as `make_contact_card` wrote it. Strip any space or
line break that a paste has added around the string before `from_str`.

## 15. Persistence: recordstore-backed logs (still offline)

`RecordStoreAuthorLog` gives the same log interface as `AuthorLog`, but
backed by `recordstore` — meaning it can survive a process restart, and
(section 16) can be pointed at a real Swarm feed with no code changes.
This example uses `recordstore`'s in-memory backend, so it's still fully
offline:

```python
from recordstore import RecordStore, MemoryBytesStore
from ucomm.store import RecordStoreAuthorLog

store = RecordStore(MemoryBytesStore())
alice_log = RecordStoreAuthorLog(store, channel_id, alice)
alice_log.append(signed)
root = store.commit()          # nothing is durable until you commit

# Simulate a fresh process opening the same store at the same root:
reopened = RecordStore.at(root, store._blobs)
reopened_log = RecordStoreAuthorLog(reopened, channel_id, alice)
print(list(reopened_log) == [signed])
# True
```

## 16. Optional: real Swarm feed I/O

This section needs a Bee node you can reach over HTTP, and, to publish
anything, a **funded, usable, immutable postage batch** on it. Read this
whole section before running anything — buying a batch spends real money
if the node is on mainnet.

**Before you do anything else, find out what network the node is actually
on:**

```bash
curl -s http://localhost:1633/wallet
```

Look at `chainID` in the response. `100` is **Gnosis Chain mainnet** — real
funds. If you don't recognize the chain id, or the wallet has a balance you
didn't expect, stop and check with whoever runs the node before spending
anything. Reads cost nothing; only *writing* (which needs a batch) spends.

If the node has no usable batch (`curl -s http://localhost:1633/stamps`
shows `{"stamps": []}` or nothing usable), you need one before you can
write. Buying one is a deliberate, explicit action — not something to
script blindly:

```bash
# Check current price/validity first -- currentPrice moves over time, so
# don't reuse a number from an old run of this guide:
curl -s http://localhost:1633/chainstate
# {"currentPrice": <price>, "minimumValidityBlocks": <floor>, ...}

# amount = blocks * currentPrice, with blocks comfortably above the floor
# (the purchase is rejected if it's too close to the minimum by the time
# the tx confirms). depth 17 is Bee's practical minimum for a small test.
# immutable=true matters: feeds need immutable stamps (CLAUDE.md's "Swarm
# facts to respect"). This bought a real batch for ~0.016 BZZ on 2026-07-26
# with price 68397 and a 18000-block window -- recompute, don't reuse.
curl -s -X POST "http://localhost:1633/stamps/<amount>/17?immutable=true&label=my-test"
# {"batchID": "...", "txHash": "..."}

# Poll until usable (can take ~30-60s for the purchase tx to confirm):
curl -s http://localhost:1633/stamps/<batchID>
```

(If you have `swarmfs` installed, `swarmfs.stamps.StampManager.plan()` /
`.buy()` compute and execute this for you, with the same "plan first, spend
only when you call `.buy()`" separation -- convenient, but not a `ucomm`
dependency, so not assumed here.)

With a usable batch id in hand, `ucomm.bee` wires a real log straight onto
a Swarm feed — the exact same `RecordStoreAuthorLog` interface as section
15, just backed by the network instead of memory:

```python
import os
from ucomm.bee import open_author_feed_log

api_url = "http://localhost:1633"
batch_id = "<your usable batch id>"
channel = "my-test-channel-" + os.urandom(4).hex()
secret = os.urandom(32).hex()   # keep it: a Signer does not hand the secret back
key = Signer(secret)
author = address_of(key)

store, log = open_author_feed_log(
    api_url, channel, signer_hex=secret, postage_batch_id=batch_id,
)

unsigned = Envelope(channel=channel, author=author, seq=1,
                     kind=EventKind.MESSAGE, inline=b"hello swarm")
log.append(sign_envelope(unsigned, key))
store.commit()      # this is the network write

# A different process, reading the same feed cold:
_reopened_store, reopened_log = open_author_feed_log(
    api_url, channel, signer_hex=secret, postage_batch_id=batch_id,
)
print(list(reopened_log))   # the same signed envelope, read back from Swarm
```

This exact flow is what `tests/test_bee_live.py` runs and asserts on. To
run it yourself once you have a node and a batch:

```bash
UCOMM_BEE_API_URL=http://localhost:1633 \
UCOMM_BEE_POSTAGE_BATCH_ID=<your batch id> \
pytest tests/test_bee_live.py -v
```

```
tests/test_bee_live.py::test_author_log_round_trips_through_a_real_feed PASSED

============================== 1 passed in 10.35s ==============================
```

That's a real run against a live Bee 2.8.1 node, not a hypothetical — the
same test has now passed on more than one occasion, including reusing a
previously-bought batch well within its TTL (buying a fresh one every run
isn't necessary — check `usable`/`batchTTL` on your existing batch first,
per the stamp-checking guidance earlier in this section).

It's skipped automatically if those environment variables aren't set,
which is why the normal `pytest` run in section 3 doesn't touch the
network at all — the "103 passed, 1 skipped" you saw there becomes "104
passed, 0 skipped" the moment you run the full suite with both variables set.

## 17. Development workflow

```bash
pytest -q               # full offline suite
mypy src                 # strict type checking, must be clean
ruff check src tests     # linting; `--fix` for the auto-fixable ones
```

All three are clean on `main`. If you're adding something, keep them that
way — CI-equivalent hygiene, even though there's no CI configured yet.

## 18. Where to go next

- `docs/DESIGN.md` — the full architecture: two planes, the channel kernel,
  profiles, transports, identity, encryption.
- `docs/ATTENTION.md` — the priority algebra and policy engine in depth,
  plus the incentive mechanisms (bonds, reputation) not yet built.
- `../ROADMAP.md` — module map, milestones, and the open issue list. M0
  and M1 are done; M2 (notification daemon, universal inbox, first
  bridges) is in progress: directory, dashboard, read-state aggregation,
  the hint-delivery interface, and the IMAP bridge's conversion layer are
  done (sections 11–13 above); a real hint backend, IMAP's live fetch
  loop, and the Nostr bridge are what's left.
- `CLAUDE.md` — the invariants this codebase won't violate without a
  design discussion first, and the current-state summary kept in sync with
  every change.
