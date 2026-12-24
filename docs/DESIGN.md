# DESIGN — universal communicator middleware

Status: draft for discussion. Companion documents: ATTENTION.md (priority model
and mechanisms), RECOMMENDATION.md (discovery layer), ../ROADMAP.md (build plan).

## 1. Thesis and prior art

All person-to-person(s) communication apps are parameterizations of one object:
get media from one or more people to one or more people, subject to a policy on
attention. The differences — email vs. chat vs. calls vs. streams vs. social —
reduce to a small parameter vector (§4).

Evidence this works: **Nostr** — one tiny signed-event schema plus "kinds"
produced chat, social feeds, marketplaces, streaming, and publishing without
redesigning the substrate. Its weaknesses (relay centralization, no storage
guarantees, free-to-send spam) are precisely what Swarm's storage incentives and
postage economics fix.

The cautionary tale: **XMPP** — an extensible core whose extensions (XEPs)
fragmented until interop became nominal. The defense adopted here is a kernel
small enough to fit on a page, plus a small set of blessed **profiles** with
conformance tests (§4), instead of free-form parameter soups.

Other prior art deliberately borrowed from:
- Secure Scuttlebutt / Hypercore: per-author append-only logs as the unit of
  authority; a "place" is a set of logs plus a merge rule.
- Matrix: event DAG with causal references; state resolution scoped per channel.
- Waku: RLN rate-limiting nullifiers for spam resistance at open write points.
- MLS (RFC 9420): asynchronous group key management.
- Petname systems / Spritely: local naming, no global namespace.

## 2. The two-plane split

The single most important structural decision. Attila Lendvai's taxonomy phases
("1) request the recipient's attention, 2) deliver the payload") become two
protocol planes:

- **Control plane**: invitations, channel negotiation, receipts, presence,
  membership changes. Small, structured, priority-annotated envelopes. This is
  what the universal inbox and notification daemon consume.
- **Data plane**: payload delivery — text, audio, video, files. Pointers into
  Swarm content (or live transports) referenced from control/data events.

Legacy apps conflate the planes (a message *is* its own notification), which is
why notification policy is unportable across apps. Once the control plane is a
standard schema, the universal inbox is a query, not an integration project.

## 3. Channel kernel

### 3.1 Definition

> A **channel** is (a) a set of per-author append-only logs, (b) a merge rule,
> and (c) a parameter vector fixed in a genesis record.

Each participant writes only to their own single-owner log (their outbox for
that channel). Readers subscribe to all member logs and merge locally. There is
no shared-write state on the hot path — no consensus, no contention — which maps
exactly onto Swarm single-owner chunks and feeds. Multi-writer state appears
only at **rendezvous points** (§6), which is where GSOC lives.

The author-log layer is a versioned key → record stream; **recordstore** is the
natural persistence substrate (one record per chunk, deterministic encoding,
POT-indexed). ucomm should be a downstream consumer of recordstore, not a
parallel storage effort.

### 3.2 Envelope schema

Every event on any channel, both planes, is one envelope:

```
Envelope {
  channel:   ChannelId          # hash of the genesis record
  author:    PubKey             # device subkey, delegated from root identity
  seq:       u64                # per-author sequence number (log position)
  refs:      [EventHash]        # causal parents (DAG); empty if ordering=none
  kind:      EventKind          # message | invitation | receipt | control | presence
  media:     MediaDescriptor    # mime, size, codec hints
  payload:   SwarmRef | inline  # encrypted content, or pointer to it
  attention: Option<AttentionClaim>   # see ATTENTION.md; on invitations/first contact
  sig:       Signature
}
```

`AttentionClaim` carries claimed importance and urgency (log-scale), a relevance
time window after which the request self-expires, the requested interactivity
level (0–100, Attila's continuity-of-attention axis), expected duration, and
optional collateral (bond reference or stamp proof). All claim fields are
**advisory**; see receiver sovereignty (§9).

**One spelling** (decided 25 December 2026). `author` is written as the 40
lower-case hex digits of the signer's address, and `sig` as 130 lower-case
hex digits for `r ‖ s ‖ v`, with `v` 27 or 28 and the low `s`. Nothing
stands before, between or after the digits. A reader refuses every other
spelling, though it would recover the same signer. The reason is that an
event's hash covers `sig`, and `refs` and the merge (§3.4) know an event by
that hash: if a second spelling verified, anyone could turn one signed event
into two without holding the key. The rule also gives a key one name: an
author who signed under another spelling of its own address would otherwise
appear as a second author. Contact cards follow the same rule. The holder of
a key can still sign the same content twice and get two signatures; that is
the author's own doing, and this rule does not cover it. The check on the
signature's bytes is `swarmfs.signer.is_canonical`.

### 3.3 Genesis parameters

The genesis record (whose hash is the ChannelId) fixes:

| Parameter | Values |
|---|---|
| membership | fixed list \| invite-capability \| open |
| media set | subsets of {text, audio, video, file}; each independently deliverable |
| persistence | permanent \| ephemeral (crypto-shredding; see §8) \| archival-optional |
| ephemeral TTL | optional duration for ephemeral persistence (Signal-style disappearing messages, configured per channel like everything else here — not per message) |
| privacy | public \| ACT-gated \| E2EE(scheme) |
| ordering | causal-DAG merge \| per-author independent \| moderator-sequenced |
| write policy | anyone \| members \| single broadcaster |
| rate limits | per-member message budget per epoch |
| priority offset | suggested (advisory) offset applied by subscribing clients |

### 3.4 Ordering and merge

Ordering is a channel parameter, not a global commitment:
- **causal-DAG**: events reference parents (`refs`); merge is a deterministic
  topological linearization with a tie-break (hash order). Chat, forums.
- **per-author independent**: no cross-author order needed. Social feeds,
  broadcasts.
- **moderator-sequenced**: a designated sequencer log establishes total order.
  Moderated rooms, auctions-over-channels later.

Richer CRDT semantics (collaborative documents) are out of scope for the kernel;
they live in payloads. The kernel guarantees only signed, causally-annotated,
per-author-ordered event delivery.

## 4. Profiles: apps as parameter settings

| Profile | Topology | Interactivity | Persistence | Privacy | Invitation granularity |
|---|---|---|---|---|---|
| mail | 1:few | 0 (async) | permanent | optional E2EE | per-message |
| chat | 1:1, N:M closed | 0–100 | permanent | E2EE | standing (channel-level accept) |
| call | 1:few | ~100 | ephemeral, opt. recording | E2EE | per-session, high urgency |
| open-band ("CB radio") | N:M open topic | ~100 | ephemeral | open | standing, low ceiling |
| broadcast (radio/music/video) | 1:N | live | optional archive | public | subscription |
| social | 1:N + reply graph | 0 | permanent | public or ACT | follow = standing accept, low ceiling |
| forum | N:M | 0 | permanent | member ACT | standing, per-thread offsets |

Observations that keep the model honest:
- A "follow" is a standing acceptance of a channel at a low priority ceiling.
- A phone call is an invitation with interactivity≈100 and a short relevance
  window; its recording is the *same channel* with persistence enabled.
  Interactivity and relevance are independent axes, though — unlike a
  landline call, where "live now" and "ring window" are the same decision.
  A caller can set interactivity≈100 with relevance→∞ ("must be live, but
  whenever") — a live-but-patient request no legacy phone system can
  express. What that looks like on the called phone — immediate ring, a
  persistent dashboard entry, silence until the receiver is free — is the
  receiver's local policy alone (§9), never the caller's to set.
- A reply/quote is an envelope whose `refs` cross channels (subject to the
  target's privacy).

**Profile discipline (anti-XMPP rule):** apps claim profiles, not ad-hoc
parameter combinations. Each profile ships a conformance test suite. New
profiles require a spec change, not a config file. The kernel never grows to
accommodate a profile; profiles compose kernel features only.

## 5. Transports

The interactivity axis is honest about what Swarm is: addressable persistence,
not packet delivery.

| Transport | Role | Constraints (from Bee 2.8.x) |
|---|---|---|
| **Feeds / single-owner chunks** | author logs, channel directories, profile state | immutable stamps required for feeds; content persists while stamps are funded |
| **GSOC** (Graffiti Single-Owner Chunks) | many-writers-to-one-address rendezvous: open mailboxes, group discovery, notification fan-in | subscriber must be a **full node** in the target neighborhood (mined identifier); use **mutable** stamps; pub/sub layer still in progress (V. Tóth, V. Trón) |
| **PSS** | point-to-point push (notification hints, signaling) | receiving node must be **full** to subscribe; targets capped at 4 hex chars in bee-js |
| **WebRTC** | the **call** profile only: 1:few, truly interactive audio/video (interactivity ≳ 50) | signaling (SDP/ICE) carried as channel control events over Swarm; optional archival written back to the same channel log |
| **HLS segments over feeds** | the **broadcast** profile: 1:N live/VOD | not built or owned by ucomm — Solar Punk Ltd's own streaming line (`swarm-hls-stream`, superseded by the in-design `Swarmcast`) already does this: segments uploaded to Swarm, a feed-based manifest for playback. ucomm's role is control-plane only (invitation/presence/"who's live", the attention decision on whether that interrupts you) |

**Performance implication of the WebRTC split (M4, not built yet):** ucomm
only touches a call/stream at setup and, if enabled, archival — never the
live media itself. Signaling is a handful of small envelopes exchanged
through the normal channel/signing/policy path, so it inherits Swarm's
actual latency — feed writes/reads aren't instant, and `recordstore`'s
`SwarmFeedPointer` documents real feed-lookup flakiness it already works
around — so connection setup will plausibly take longer than a dedicated
low-latency signaling server would. Once connected, audio/video
flows entirely over WebRTC's own SRTP data plane, direct or via TURN,
never touching Swarm or an envelope — no per-frame or per-packet cost,
by design, because Swarm is addressable persistence, not packet delivery.
Discrete in-call control events (mute, hold, transfer, renegotiation), if
modeled as channel envelopes, each pay the normal write-and-verify cost
when they happen — fine in practice since they're occasional, not
continuous, but not literally free either. **Requirement for when M4 is
built:** optional archival must write back to the channel log
asynchronously/best-effort — nothing on the live media path may block on
a Swarm write.

**Broadcast is deliberately not ucomm's to build (checked against Solar
Punk Ltd's actual roadmap, not assumed).** `swarm-hls-stream` is real,
working HLS-segments-on-Swarm-feeds infrastructure; `Swarmcast` is its
named successor, still at the design stage, not finalized. ucomm should
track that design rather than duplicate it, contributing control-plane
thinking (invitation/presence/attention) if there's appetite for it, not
an independent transport. The same check surfaced that Solar Punk already
has a real, production chat feature (threads, likes, reactions) built on
Swarm feeds with Waku used *only* as a push signal to avoid polling —
never for message storage. That's real evidence the narrow "feed is
truth, Waku is a hint" pattern (the same shape as `ucomm.hints`) works in
production, distinct from the "adopt Waku as the whole transport" option
weighed and set aside above — still not a chosen backend for D-4
(invariant 7 still applies), but no longer a purely theoretical one either.
ucomm's own chat profile is intentionally **complementary** to that
existing system, not a replacement candidate — a generic, portable
reference implementation that exists alongside it, by deliberate choice,
not an oversight.

### Light clients and the full-node boundary

**Nothing built so far needs a full node.** Feeds are point lookups —
"fetch/push the chunk at this address" — which is exactly what a light
node does via its full-node peers, with no standing position of its own in
the network. Everything shipped through M2 (channel kernel, signing, the
chat profile, receipts, the directory, the dashboard) runs entirely on
feeds. GSOC and PSS are a different kind of operation: "be reachable at
this address for things that arrive over time" — GSOC because noticing a
new write at a shared mailbox address relies on ordinary chunk replication
to that address's neighborhood, PSS because a target names a neighborhood
(as few as 4 hex chars) that traffic gets routed *to*, not looked up *by*.
Both require occupying a stable position in the Kademlia topology that
other nodes route toward or replicate to — the storage/relay obligation
light nodes are specifically built to opt out of. This isn't a Bee gap to
patch; it's structural to what "light node" means.

Consequence: PSS/GSOC subscription is delegated to a user-chosen full node
(their own, a household node, or a paid service) that forwards hints to
devices. This "notification relay" is a real, and currently unavoidable,
centralization point for the *push/discovery* layer specifically — not the
content layer, which stays on feeds and needs no relay at all. The relay
sees traffic metadata (which encrypted channels are active, roughly how
often) rather than content, but that is not a small caveat: who talks to
whom and how often is exactly what traffic analysis targets, often more
useful to an adversary than content would be. Metadata minimization at the
relay is an **open, unsolved problem** (ROADMAP, issue K-9) — not something
already mitigated.

The honest tradeoff this leaves: a user can run ucomm entirely today by
polling their own feeds directly — fully self-sovereign, no relay, no full
node — at the cost of latency (new events are found on the next poll, not
the instant they land). Wanting near-instant push, which is what most
people expect from a "communicator," currently means trusting a full
node — yours or someone else's — full stop; there is no third,
light-and-decentralized option on Swarm today. Delegation is opt-in on top
of a fully working baseline, not a structural requirement to use any of
this, but it's the honest ceiling on how decentralized the *fast* path can
be until Swarm's own light-client story for PSS/GSOC changes.

Uptime specifically: a relay only needs to be up to deliver the *push*
promptly — content itself persists on the network's actual full nodes
regardless of whether your chosen relay was online when it landed, so a
relay outage costs latency (fall back to polling), not data. That said,
"run your own full node" was never a realistic claim about phones or
laptops — both have exactly the availability pattern (battery/mobility,
routine suspend-and-close) that makes them poor full-node hosts. Read
literally, it only ever meant a small dedicated always-on box. Honest
prediction, not a hopeful one: most users will end up on a household node
or a paid relay service, not one they personally run — the same shape
every DHT-based P2P system with a routing/storage role has landed on (Tor
relays, IPFS, Lightning routing nodes). That's not a ucomm-specific
failure; it's inherited, and bounded to this one layer.

**Planning stance (CLAUDE.md invariant 7): design as if full nodes and
native GSOC/PSS pub/sub never mature.** Not pessimism — a discipline
against quietly depending on either. Candidates for the D-4 hint path
should be considered on that basis:

- **Bee-native PSS**, once a subscriber's full-node arrangement exists —
  the "in-stack" answer, no second protocol, but inherits every constraint
  above.
- **Native GSOC pub/sub** (Tóth, Trón; ROADMAP issue N-2) is Swarm's own
  attempt at solving exactly this — the reason the design tracks it rather
  than reaching outside Swarm. It's still in progress, and there's no
  reason to expect it eliminates the uptime tension rather than just
  keeping it Swarm-native — the question it answers is *whose stack*, not
  *whether someone has to stay online*.
- **Waku** solves the light-client-push gap directly (its `filter`/
  `light-push` protocols exist for exactly this) but is additive, not
  substitutive, complexity: no persistence of its own (Swarm is still
  needed underneath), a second bootstrap/liveness model, and its own
  on-chain RLN membership economics on top of everything already invested
  in Bee specifically. Solves the gap by doubling the stack.
- **A lightweight off-Swarm pub/sub service** (e.g. ntfy) is the simplest
  option and a legitimate interim D-4 backend — but only under invariant
  7's guardrails: behind the same swappable interface a native path would
  use, never required for baseline (poll-only must always fully work), and
  labeled interim with its revisit condition, not adopted as *the* answer
  because it was the easiest one available.

## 6. Rendezvous

Everything among known contacts runs today on feeds + PSS: each party learns the
other's log addresses at contact exchange. Rendezvous is only needed for:

1. **Unsolicited first contact** — an open GSOC mailbox per identity, where
   strangers post contact-request envelopes. This is exactly where the spam
   economics of ATTENTION.md (postage floor, bonds, RLN) concentrate.
2. **Discovery of open channels/groups** — GSOC-backed topic registries.

Both sit behind a `Rendezvous` interface with three planned implementations:
in-memory (tests), PSS-based shim / static bootstrap (interim), GSOC (target).
This is what makes it sensible to build now rather than wait for GSOC to land.

## 7. Identity and web of trust (standalone library)

Per Attila's implementation note, independently useful components are standalone
libraries. Identity/WoT is the clearest case:

- Root keypair per person; **device subkeys** via signed delegation certificates
  (with expiry and revocation events published on the identity's own log).
- **Petnames** locally; no global namespace. Contact list stored private on
  Swarm (ACT or E2EE), synced across devices.
- **WoT edges** as optionally-published signed attestations ("I know this key,
  confidence c"). Consumed by the attention engine (default ceilings for
  strangers, ATTENTION.md §4) and the recommendation layer (neighborhood
  construction, RECOMMENDATION.md §3).
- Alignment target: the ecosystem "Swarm ID" work — track it, don't fork it.

## 8. Encryption and the honest tension

- 1:1: double ratchet.
- Groups: **MLS (RFC 9420)** — designed for asynchronous delivery, maps well to
  logs; epoch state carried as control events.
- Public-ish channels: **ACT** gating at the storage layer. Two ACT properties
  must be surfaced in UX, not hidden: losing the history reference is permanent
  loss of access, and **revocation is forward-only** (a removed grantee keeps
  whatever they could already read).
- "Ephemeral" on an immutable replicated network can only mean
  **crypto-shredding**: keys destroyed on schedule, ciphertext persists until
  stamps lapse. Forward secrecy holds (past keys deleted), but ephemerality is a
  key-lifecycle property, not a data-deletion guarantee. The spec says this
  plainly; apps must too. The schedule is `Genesis.ephemeral_ttl_seconds`
  (§3.3) — a duration, not a yes/no, the same idea as Signal's per-chat
  disappearing-messages timer. It's still a *schedule for key destruction*,
  not message deletion: the same "ciphertext persists while stamps are
  funded" caveat applies regardless of what TTL is set. `None` means
  "unspecified" (a profile default decides), not "never" — `PERMANENT`
  persistence is how a channel says "never."

## 9. Receiver sovereignty (normative principle)

Everything a sender or a channel declares — priority, offsets, importance,
suggested anything — is advisory. The protocol guarantees only that claims are
signed and optionally collateralized. The receiver's local policy engine is the
sole authority over the receiver's attention. No protocol message can force a
notification. This principle is load-bearing for the whole attention layer and
is enforced in code by keeping claim parsing and policy evaluation in separate
modules with a one-way dependency.

## 10. Universal inbox and notification daemon

- The user keeps a private **channel directory**: a log listing every channel
  they participate in, across all apps, with local per-channel policy overrides.
- One **notification daemon** per device subscribes (PSS hints via the relay,
  plus feed polling) to the control planes of everything in the directory,
  computes effective priority (ATTENTION.md §3), and emits **graded**
  notifications. Apps register as renderers for profiles; they never touch the
  OS notification system directly.
- **Read-state is a synced event kind**: receipts written to a personal state
  log, so reading in one client clears everywhere. `RECEIPT`'s meaning (the
  acknowledged event's hash, as a small `inline` pointer) is a kernel-level
  convention (`ucomm.log.read_state`, issue D-3), not a chat-profile one --
  it has to be, for the daemon to aggregate it across every profile.
- **Relevance expiry is enforced**: expired invitations drop from the active
  dashboard to the obsolete timeline without ever demanding attention.
- The dashboard is Attila's: active requests ordered by effective priority
  (including sub-threshold calls, silently filed), plus a timeline of obsolete
  requests, filterable by initiator.

### Adoption wedge: the attention firewall

The daemon delivers value before any native app exists, given **bridges**:
adapters ingesting Matrix, Nostr, email (IMAP), and RSS into the same envelope
schema and policy engine. A personal attention firewall — unified inbox, one DND
policy with exceptions, across everything — is a product people would run for
its own sake. Come for the unified DND, stay for the protocol. This also fits
Swarm's middleware-not-destination positioning.

This M2 set is the open-protocol bridges specifically — the ones where
"adapter" means writing to a public spec, not reverse-engineering a client.
Closed-platform daily drivers (the Signal messaging app, Telegram, WhatsApp,
Messenger) are real demand but a materially different, harder problem per
platform; see ../ROADMAP.md's "Explicitly deferred" for the feasibility
breakdown rather than treating it as one bridge-shaped task.

## 11. Risks

- **Inner-platform effect**: the configurable everything-communicator becomes as
  complex as the sum of the apps. Defenses: one-page kernel, profile discipline
  with conformance tests, middleware owns substrate + attention, apps own UX.
- **Full-node dependency** for PSS/GSOC subscription pushes casual users
  toward relays (§5, "Light clients and the full-node boundary"); this is a
  real centralization point for the push/discovery layer, not yet
  mitigated (K-9 is a survey, not a fix). Confined to that layer, though —
  the content layer (feeds) needs no relay and works on light clients today.
- **GSOC pub/sub immaturity**: mitigated by the Rendezvous interface; also an
  opportunity — a concrete downstream consumer with stated requirements (write
  rates, mailbox spam economics, light-client needs) sharpens the protocol work.
- **Attention-claim gaming**: addressed head-on in ATTENTION.md; free-to-claim
  priority would be pinned at max by LLM spam within days.

## 12. Open questions

- ~~Is daemon dashboard state (§10) authoritative or a projection?~~
  **Resolved** (issue D-2): it's a projection, same discipline as
  `ucomm.attention.decide`. `ucomm.daemon.build_dashboard` is a pure
  function of `(directory, channel events, policy, sender contexts, clock)`
  — never persisted or synced, recomputed on demand. The private
  **channel directory** itself (§10, issue D-1) is the one piece of daemon
  state that stays authoritative, not a projection — it's curated by the
  user, not derivable from anything else (RECOMMENDATION.md §3's carve-out
  for exactly this kind of data applies here too).
