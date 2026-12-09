# RFC: Visual evidence across a context-bound handoff

Status: implemented as an opt-in version 2 conformance extension. 2026-12-08.

See [usage and conformance](handoff.md). The existing version 1 profile is unchanged.

## Motivation

A valid signed visual statement for one interaction must not become evidence for a different action when an agent hands off from sight to touch or voice. A QR observation proves a signed statement under its existing assumptions, not presence or authorization.

## Proposed change

Retain the existing visual signing and appraisal boundary. Add opt-in conformance fixtures for the versioned composition profile proposed in the [umbrella RFC](https://github.com/ketanbj/open-modality-trust/blob/research/context-bound-handoff-20261208/docs/rfc-context-bound-handoff.md). The verifier issues and stores the exact challenge with a unique modality nonce, shared interaction identifier and profile digest; the visual proof must bind the entire challenge. If the current signed envelope cannot carry the new fields, introduce an explicit version rather than stripping unknown fields. Keep the QR transport and single-modality profile compatible.

A visual response is admissible only when its signature, statement digest, action, audience, interaction and freshness match the expected visual challenge. Never accept an agent-supplied replacement challenge as authoritative. Keep owner grants outside the observation and return only the existing visual guarantees.

## Tests and evaluation

- Valid QR-derived signed statement completes the sight leg of a paired interaction.
- Same statement or signature from another interaction, changed action/arguments/purpose, substituted issuer, expired challenge and altered profile are rejected.
- Copying the visual leg into the tactile slot or replaying it after the paired receipt is rejected by the shared verifier.
- Missing tactile evidence cannot be silently converted to a successful visual-only decision under a conjunction grant.
- Existing sight-only fixtures continue to pass. Compare encoded payload size, acquisition latency and rejection behavior against the current visual path; keep historical measurements unchanged.

This change does not establish that the camera, QR code and tactile sensor were physically co-located. The shared verifier owns policy and receipt semantics; implement the adapter after its versioned profile is agreed.
