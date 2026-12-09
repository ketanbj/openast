# OPENAST tests

From this repository root after [setup](../docs/development.md):

```sh
make test
```

The adapter tests cover its actual parser/protocol and the committed public
synthetic fixture. Shared grant, role separation, revocation, replay, rollback and
concurrency behavior is covered by `core/tests` in the umbrella. Use the umbrella's
`make test` after a shared-core change. Tests and benchmark measurements serve
different purposes; see [recorded evidence](../docs/benchmarks/README.md).

`test_handoff.py` covers opt-in v2 evidence carried through real QR pixels and
paired sight/tactile acceptance/rejection. Install OpenATT source as well to run
its paired cases; CI installs a pinned peer so these cases run there. See
[handoff conformance](../docs/handoff.md) for the requirement matrix and local
comparison command.
