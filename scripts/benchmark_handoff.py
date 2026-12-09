"""Compare generated QR acquisition for v1 and opt-in composition v2.

This records local signing/encoding/decoding costs, not camera or display latency.
It writes only a fresh ignored output and never alters historical measurements.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import statistics
import tempfile
import time
from pathlib import Path

import modality_trust.composition
from modality_trust import Action, Gateway, Signer, digest
from modality_trust import verify as verify_v1
from modality_trust.composition import CompositionGateway
from modality_trust.composition import verify as verify_v2

from openast.handoff import respond as respond_v2
from openast.protocol import respond as respond_v1
from openast.visual import decode, encode


def run(trials: int) -> dict:
    display, controller = Signer.generate("display"), Signer.generate("controller")
    statement = {"ready": True}
    action = Action("agent", "record", "order/42", "pickup", {"statement_digest": digest(statement)})
    rows, rejection_rows = [], []
    with tempfile.TemporaryDirectory() as directory:
        for version, gateway_type, respond, verify in (
            (1, Gateway, respond_v1, verify_v1),
            (2, CompositionGateway, respond_v2, verify_v2),
        ):
            gateway = gateway_type(
                str(Path(directory) / f"v{version}.sqlite3"),
                audience="backend",
                attesters={
                    "sight": {"display": display.public_key},
                    "tactile": {"controller": controller.public_key},
                },
                delegators={},
                clock=lambda: 1000,
            )
            for trial in range(trials):
                challenge = (
                    gateway.challenge(action, "sight")
                    if version == 1
                    else gateway.challenge_set(action)["challenges"]["sight"]
                )
                start = time.perf_counter_ns()
                evidence = respond(display, challenge, action, statement, now=1000)
                image = encode(evidence)
                decoded = decode(image)
                acquisition_ns = time.perf_counter_ns() - start
                assert evidence == decoded
                verify(decoded, {"display": display.public_key}, "sight-evidence")
                rows.append(
                    {
                        "version": version,
                        "trial": trial,
                        "evidence_bytes": len(evidence),
                        "qr_width_pixels": image.width,
                        "local_acquisition_ns": acquisition_ns,
                    }
                )
            for case in ("valid", "wrong-statement", "changed-action", "expired", "wrong-issuer"):
                try:
                    selected_action = (
                        Action("agent", "record", "order/42", "another-purpose", action.document["arguments"])
                        if case == "changed-action"
                        else action
                    )
                    evidence = respond(
                        display,
                        challenge,
                        selected_action,
                        {"ready": False} if case == "wrong-statement" else statement,
                        now=challenge["expires_at"] if case == "expired" else 1000,
                    )
                    keys = (
                        {"other": controller.public_key}
                        if case == "wrong-issuer"
                        else {"display": display.public_key}
                    )
                    verify(decode(encode(evidence)), keys, "sight-evidence")
                    accepted, reason = True, "accepted"
                except ValueError as error:
                    accepted, reason = False, str(error)
                assert accepted == (case == "valid")
                rejection_rows.append(
                    {"version": version, "case": case, "accepted": accepted, "reason": reason}
                )
    summaries = {}
    for version in (1, 2):
        selected = [row for row in rows if row["version"] == version]
        summaries[f"v{version}"] = {
            "trials": len(selected),
            "median_evidence_bytes": statistics.median(row["evidence_bytes"] for row in selected),
            "median_qr_width_pixels": statistics.median(row["qr_width_pixels"] for row in selected),
            "median_local_acquisition_ns": statistics.median(row["local_acquisition_ns"] for row in selected),
        }
    return {
        "profile": "openast-handoff-local-v1",
        "synthetic": True,
        "measurement": "local signing plus QR encode/decode; excludes physical camera/display acquisition",
        "historical_measurements_changed": False,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "packages": {
                name: importlib.metadata.version(name) for name in ("qrcode", "zxing-cpp", "Pillow", "numpy")
            },
            "source_sha256": {
                str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in (
                    Path(__file__),
                    Path(__file__).resolve().parents[1] / "src/openast/handoff.py",
                    Path(__file__).resolve().parents[1] / "src/openast/visual.py",
                    Path(modality_trust.composition.__file__),
                )
            },
        },
        "summary": summaries,
        "rows": rows,
        "rejections": rejection_rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=10)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.trials <= 1000:
        parser.error("--trials must be between 1 and 1000")
    root = Path(__file__).resolve().parents[1]
    destination = args.output.resolve()
    if not destination.is_relative_to(root / "output"):
        parser.error("--output must be inside this repository's ignored output/ directory")
    if destination.exists():
        parser.error("--output must name a fresh file")
    destination.parent.mkdir(parents=True, exist_ok=True)
    report = run(args.trials)
    with destination.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(json.dumps(report["summary"], indent=2))


if __name__ == "__main__":
    main()
