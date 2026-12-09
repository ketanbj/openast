"""Visual conformance for the opt-in v2 composition profile and unchanged QR path."""

import copy

import pytest
from modality_trust import Action, Contract, Denied, Signer, digest, unpack
from modality_trust import verify as verify_v1
from modality_trust.composition import CompositionGateway, grant, sign, verify

from openast.handoff import respond
from openast.protocol import respond as respond_v1
from openast.visual import decode, encode

STATEMENT = {"ready": True}


@pytest.fixture
def context(tmp_path):
    display, controller, owner = (Signer.generate(name) for name in ("display", "controller", "owner"))
    action = Action("agent", "record", "order/42", "pickup", {"statement_digest": digest(STATEMENT)})
    clock = [1000]
    gateway = CompositionGateway(
        str(tmp_path / "state.sqlite3"),
        audience="backend",
        attesters={
            "sight": {"display": display.public_key},
            "tactile": {"controller": controller.public_key},
        },
        delegators={"owner": owner.public_key},
        clock=lambda: clock[0],
    )
    challenge_set = gateway.challenge_set(action)
    token = grant(owner, gateway.profile(action), now=1000)
    gateway.register_grant(token)
    return gateway, action, display, controller, owner, challenge_set, token, clock


def visual(context, challenge=None, signer=None):
    _, action, display, _, _, challenges, _, _ = context
    return decode(
        encode(
            respond(
                signer or display, challenge or challenges["challenges"]["sight"], action, STATEMENT, now=1000
            )
        )
    )


def paired(context):
    trace = pytest.importorskip("openatt.trace")
    _, action, _, controller, _, challenge_set, _, _ = context
    challenge = challenge_set["challenges"]["tactile"]
    return {
        "sight": visual(context),
        # Use the existing tactile acquisition/appraisal boundary as the peer;
        # this fixture does not require circular adapter release dependencies.
        "tactile": sign(
            controller,
            "tactile-evidence",
            {
                "challenge": challenge,
                "observation": {
                    "profile": trace.PROFILE,
                    "resource": action.document["resource"],
                    "samples": trace.simulate(challenge),
                },
            },
        ),
    }


def commit(context, evidence):
    gateway, action, _, _, _, challenges, token, _ = context
    return gateway.commit_composition(evidence, token, action, challenges["interaction_id"])


def test_qr_preserves_complete_v2_challenge_and_existing_visual_guarantees(context):
    _, action, display, _, _, challenge_set, _, _ = context
    evidence = visual(context)
    protected = verify(evidence, {"display": display.public_key}, "sight-evidence")
    assert protected["v"] == 2
    assert protected["body"]["challenge"] == challenge_set["challenges"]["sight"]
    assert protected["body"]["observation"] == {
        "profile": "signed-qr-v1",
        "resource": action.document["resource"],
        "statement_digest": digest(STATEMENT),
    }
    with pytest.raises(ValueError):
        verify_v1(evidence, {"display": display.public_key}, "sight-evidence")
    with pytest.raises(ValueError):
        respond_v1(display, challenge_set["challenges"]["sight"], action, STATEMENT, now=1000)


@pytest.mark.parametrize("field", ["principal", "action", "resource", "purpose", "arguments"])
def test_display_rejects_changed_exact_action(context, field):
    _, action, display, _, _, challenges, _, _ = context
    document = action.document
    document[field] = (
        {"statement_digest": digest(STATEMENT), "quantity": 2} if field == "arguments" else "other"
    )
    with pytest.raises(ValueError, match="another action"):
        respond(display, challenges["challenges"]["sight"], Action(**document), STATEMENT, now=1000)


@pytest.mark.parametrize("mutation", ["expired", "future", "version", "extra-field", "wrong-statement"])
def test_display_rejects_invalid_challenge_or_statement(context, mutation):
    _, action, display, _, _, challenges, _, _ = context
    challenge = copy.deepcopy(challenges["challenges"]["sight"])
    statement = STATEMENT
    if mutation == "expired":
        challenge.update(issued_at=900, expires_at=1000)
    elif mutation == "future":
        challenge.update(issued_at=1001, expires_at=1030)
    elif mutation == "version":
        challenge["v"] = 1
    elif mutation == "extra-field":
        challenge["agent_context"] = "replacement"
    else:
        statement = {"ready": False}
    with pytest.raises(ValueError):
        respond(display, challenge, action, statement, now=1000)


def test_valid_qr_leg_completes_pair_once(context):
    receipt = commit(context, paired(context))
    assert "signed-statement" in receipt["guarantees"]["sight"]
    assert "reported-contact" in receipt["guarantees"]["tactile"]
    assert "human-consent" not in str(receipt["guarantees"])
    assert len(context[0].effects()) == 1
    with pytest.raises(Denied):
        commit(context, paired(context))
    assert len(context[0].effects()) == 1


@pytest.mark.parametrize(
    "mutation",
    [
        "interaction_id",
        "nonce",
        "profile_digest",
        "audience",
        "issuer",
        "issuer-key",
        "other-interaction",
        "tactile-slot",
        "missing-tactile",
        "signature",
    ],
)
def test_visual_substitution_fails_without_consuming_pair(context, mutation):
    gateway, action, display, _, _, challenge_set, _, _ = context
    evidence = paired(context)
    if mutation in {"interaction_id", "nonce", "profile_digest", "audience"}:
        challenge = {**challenge_set["challenges"]["sight"], mutation: "a" * 64}
        # Even a configured display cannot authorize an agent's replacement challenge.
        evidence["sight"] = visual(context, challenge)
    elif mutation == "issuer":
        evidence["sight"] = visual(context, signer=Signer.generate("substituted-display"))
    elif mutation == "issuer-key":
        evidence["sight"] = visual(context, signer=Signer.generate("display"))
    elif mutation == "other-interaction":
        other = gateway.challenge_set(action)
        evidence["sight"] = visual(context, other["challenges"]["sight"])
    elif mutation == "tactile-slot":
        evidence["tactile"] = evidence["sight"]
    elif mutation == "missing-tactile":
        del evidence["tactile"]
    else:
        envelope = unpack(evidence["sight"])
        body = envelope["protected"]["body"]
        body["challenge"]["audience"] = "other"
        # Preserve a validly shaped envelope while making its signature invalid.
        from modality_trust import canonical

        evidence["sight"] = canonical(envelope)
    with pytest.raises(Denied):
        commit(context, evidence)
    assert not gateway.effects()
    commit(context, paired(context))
    assert len(gateway.effects()) == 1


def test_expired_visual_pair_fails_at_verifier(context):
    evidence = paired(context)
    context[-1][0] = context[5]["challenges"]["sight"]["expires_at"]
    with pytest.raises(Denied):
        commit(context, evidence)
    assert not context[0].effects()


def test_conjunction_grant_cannot_fall_back_to_sight_only(context):
    gateway, action, _, _, _, _, token, _ = context
    with pytest.raises(Denied):
        gateway.commit(visual(context), token, action, Contract("sight"))
    assert not gateway.effects()
    commit(context, paired(context))


@pytest.mark.parametrize(
    "field,value",
    [
        ("statement_digest", digest({"ready": False})),
        ("resource", "other/42"),
        ("profile", "unknown-profile"),
    ],
)
def test_changed_visual_observation_is_rejected_even_when_resigned(context, field, value):
    evidence = paired(context)
    protected = unpack(evidence["sight"])["protected"]
    protected["body"]["observation"][field] = value
    evidence["sight"] = sign(context[2], "sight-evidence", protected["body"])
    with pytest.raises(Denied):
        commit(context, evidence)
    assert not context[0].effects()
