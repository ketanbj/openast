# Context-bound visual handoff

The opt-in `openast.handoff.respond` entry point signs the version 2 composition
challenge defined by `modality_trust.composition`. The existing `openast.respond`
API, QR transport, public fixture and version 1 signing profile remain compatible.
Import the new entry point explicitly:

```python
from openast import decode, encode
from openast.handoff import respond

challenge_set = gateway.challenge_set(action)
visual_challenge = challenge_set["challenges"]["sight"]
evidence = respond(display, visual_challenge, action, statement, now=now)
observed = decode(encode(evidence))
```

Here `gateway` is a `modality_trust.composition.CompositionGateway` configured
with separate sight and tactile attester roots and a separate owner root. `action`
is the exact immutable action, including purpose and arguments. `statement` must
match its `statement_digest`. The owner issues a composition grant for
`gateway.profile(action)` separately from observation acquisition.

The v2 envelope uses a separate signing domain. It signs the complete challenge,
including modality nonce, interaction identifier, audience, action digest,
composition profile digest and validity window. It still carries only the existing
`signed-qr-v1` resource and statement observation. The shared verifier compares
the exact persisted challenge set, independently appraises both legs and checks
the conjunction grant before consuming the pair and writing one local receipt.
An agent-supplied replacement challenge never becomes authoritative by being
signed. Missing tactile evidence cannot authorize a visual-only fallback.

Sight guarantees remain indexed under `sight`. A signed statement does not prove
the surrounding scene, display location, camera/sensor co-location or human
consent. The owner grant remains separate from the QR payload. The implementation
does not extend local SQLite atomicity to remote or physical effects.

## Conformance and local comparison

Install the compatible shared core source and this adapter, then run:

```sh
make test
python scripts/benchmark_handoff.py --trials 10 --output output/handoff/new-run.json
# Equivalent Make target:
make benchmark-handoff TRIALS=10 OUT=output/handoff/another-run.json
```

`tests/test_handoff.py` checks complete challenge carriage through real QR pixels,
unchanged visual guarantees, changed statements/actions/purpose/arguments,
substituted challenge fields/issuers, other interactions, expiry, wrong modality
slots, missing evidence, replay and conjunction downgrade. Failed paired attempts
are followed by a valid attempt to check that no partial consumption occurred.

Paired tests additionally need the OpenATT source package; they skip when it is
absent from a standalone installation. CI installs a pinned OpenATT peer and runs
all cases. The peer fixture uses the existing tactile trace and appraisal boundary
and v2 signing, so neither adapter's release depends on the other's new entry point.

The comparison records evidence byte size, QR raster dimensions, generated local
signing/encoding/decoding latency, and matched rejection cases for v1 and v2. These
costs exclude physical camera/display acquisition. Output must be a fresh file
under ignored `output/`; historical measurement artifacts are preserved.

The [RFC](rfc-context-bound-handoff.md) supplies the requirements. Shared policy,
revocation, rollback and transaction concurrency tests live in the umbrella core.
