"""Opt-in visual evidence for the version 2 context-bound composition profile.

The verifier owns challenge issuance and the stored challenge set. A display
signs the complete supplied challenge; a signature never makes that challenge
authoritative and does not establish physical association or owner permission.
"""

from modality_trust import Action, Signer, digest
from modality_trust.composition import sign, validate_challenge

from .protocol import appraise


def respond(signer: Signer, challenge: dict, action: Action, statement: dict, *, now: int) -> bytes:
    """Sign a sight leg without changing the existing single-modality profile."""
    validate_challenge(challenge, now=now, modality="sight")
    if challenge["request_digest"] != action.digest:
        raise ValueError("challenge is for another action")
    observation = dict(
        profile="signed-qr-v1", resource=action.document["resource"], statement_digest=digest(statement)
    )
    appraise(observation, challenge, action.document)
    return sign(signer, "sight-evidence", {"challenge": challenge, "observation": observation})
