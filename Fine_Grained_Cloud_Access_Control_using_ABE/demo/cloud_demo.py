"""End-to-end demo: Authority -> Data Owner -> Cloud Server -> Users.

Run:  make demo      (or: PYTHONPATH=src python demo/cloud_demo.py)

The "cloud" is a folder (demo/cloud_storage/) holding JSON files. The cloud only ever sees
ciphertexts, the public key and policy trees, never keys or plaintext.
"""
from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ehcpabe import (AccessDenied, Ciphertext, IntegrityError, SecretKey, decrypt,  # noqa: E402
                     diff_ciphertexts, encrypt, extend_external, extend_internal_attach,
                     extend_internal_graft, get_group, keygen, setup)

CLOUD = Path(__file__).resolve().parent / "cloud_storage"


def banner(text: str) -> None:
    print("\n" + "=" * 78 + f"\n  {text}\n" + "=" * 78)


class CloudServer:
    """Honest-but-curious storage. It stores and serves JSON blobs and nothing else."""

    def __init__(self, root: Path):
        shutil.rmtree(root, ignore_errors=True)
        root.mkdir(parents=True)
        self.root = root

    def put(self, name: str, ct: Ciphertext) -> int:
        data = json.dumps(ct.to_dict(), indent=1)
        (self.root / f"{name}.json").write_text(data)
        return len(data)

    def get(self, name: str) -> Ciphertext:
        return Ciphertext.from_dict(json.loads((self.root / f"{name}.json").read_text()))

    def raw(self, name: str) -> dict:
        return json.loads((self.root / f"{name}.json").read_text())

    def put_raw(self, name: str, d: dict) -> None:
        (self.root / f"{name}.json").write_text(json.dumps(d))


def try_read(who: str, sk: SecretKey, cloud: CloudServer, name: str) -> None:
    ct = cloud.get(name)
    t0 = time.perf_counter()
    try:
        out = decrypt(sk, ct)
        ms = (time.perf_counter() - t0) * 1000
        shown = ", ".join(f"{k}={v.decode()[:28]!r}" for k, v in sorted(out.items()))
        print(f"  ✅ {who:<34} reads [{shown}]  ({ms:.1f} ms)")
    except AccessDenied:
        print(f"  ⛔ {who:<34} ACCESS DENIED (policy not satisfied)")
    except IntegrityError:
        print(f"  🛑 {who:<34} INTEGRITY ERROR (tampering / collusion detected)")


def show_diff(old: Ciphertext, new: Ciphertext) -> None:
    d = diff_ciphertexts(old, new)
    print(f"  ciphertext diff → unchanged: {len(d['unchanged'])}, changed: {d['changed'] or 0}, "
          f"added: {d['added']}")


def main() -> None:
    print(f"Pairing backend: {get_group().name} (BLS12-381, Type-3 pairing)")

    banner("1. Attribute Authority: Setup + KeyGen")
    pk, msk = setup()
    staff = {
        "Dr. Alice (senior cardiologist)": ["doctor", "cardiology", "senior"],
        "Bob (cardiology nurse)": ["nurse", "cardiology"],
        "Carol (ER nurse)": ["nurse", "emergency"],
        "Dave (senior, cardiology admin)": ["cardiology", "senior"],
        "Eve (outsider)": ["visitor"],
    }
    keys = {who: keygen(pk, msk, attrs) for who, attrs in staff.items()}
    for who, attrs in staff.items():
        print(f"  issued key to {who:<34} attributes = {attrs}")

    banner("2. Data Owner: hierarchical encryption of 3 files in ONE ciphertext")
    policy = "@full( @report( @summary(doctor or nurse) and cardiology ) and senior )"
    files = {
        "summary": ("summary.txt", b"Patient P-1042: discharged, stable, follow-up in 2 weeks."),
        "report": ("report.txt", b"Diagnosis: atrial fibrillation; plan: anticoagulation."),
        "full": ("record.txt", b"FULL RECORD incl. genetic test results and psychiatric notes."),
    }
    t0 = time.perf_counter()
    ct, owner_state = encrypt(pk, policy, files)
    print(f"  encrypted in {(time.perf_counter() - t0) * 1000:.1f} ms; policy tree:\n")
    print("    " + ct.tree.pretty().replace("\n", "\n    "))
    cloud = CloudServer(CLOUD)
    size = cloud.put("patient-1042", ct)
    print(f"\n  uploaded to cloud: patient-1042.json ({size} bytes JSON);"
          f" ABE overhead = {ct.size_breakdown()['abe_overhead']} bytes")

    banner("3. Users download and decrypt (each gets exactly their levels)")
    for who, sk in keys.items():
        try_read(who, sk, cloud, "patient-1042")

    banner("4. Collusion: Carol + Dave pool their keys to read the full record")
    frank = SecretKey("carol+dave", keys["Dave (senior, cardiology admin)"].D,
                      {**keys["Carol (ER nurse)"].comps,
                       **keys["Dave (senior, cardiology admin)"].comps})
    print(f"  pooled attributes = {sorted(frank.attrs)}  (would satisfy the policy!)")
    try_read("Carol+Dave (colluding)", frank, cloud, "patient-1042")

    banner("5. Malicious cloud flips one bit of the full record")
    raw = cloud.raw("patient-1042")
    body = bytearray(__import__("base64").b64decode(raw["levels"]["full"]["body"]))
    body[-1] ^= 1
    raw["levels"]["full"]["body"] = __import__("base64").b64encode(bytes(body)).decode()
    cloud.put_raw("patient-1042-tampered", raw)
    try_read("Dr. Alice on tampered copy", keys["Dr. Alice (senior cardiologist)"], cloud,
             "patient-1042-tampered")

    banner("6. EXTERNAL extension: add an audit log above everything (no re-encryption)")
    t0 = time.perf_counter()
    ct2, st2, rep = extend_external(pk, ct, owner_state, "board_member", "audit",
                                    b"Audit: record accessed 14 times this month.")
    print(f"  done in {(time.perf_counter() - t0) * 1000:.1f} ms → {rep.note}")
    show_diff(ct, ct2)
    cloud.put("patient-1042", ct2)
    keys["Dr. Alice + board seat"] = keygen(pk, msk, ["doctor", "cardiology", "senior",
                                                      "board_member"])
    for who in ("Dr. Alice (senior cardiologist)", "Dr. Alice + board seat"):
        try_read(who, keys[who], cloud, "patient-1042")

    banner("7. INTERNAL extension (no update): new file for an existing sub-policy")
    cardio_leaf = next(n for n in ct2.tree.leaves() if n.attr == "cardiology")
    t0 = time.perf_counter()
    ct3, st3, rep = extend_internal_attach(pk, ct2, st2, cardio_leaf.id, "ward_notice",
                                           b"Cardiology ward: visiting hours changed to 4-6 pm.")
    print(f"  existing node {cardio_leaf.id} = '{cardio_leaf.attr}' is now level @ward_notice "
          f"({(time.perf_counter() - t0) * 1000:.1f} ms)")
    show_diff(ct2, ct3)
    cloud.put("patient-1042", ct3)
    try_read("Bob (cardiology nurse)", keys["Bob (cardiology nurse)"], cloud, "patient-1042")
    try_read("Carol (ER nurse)", keys["Carol (ER nurse)"], cloud, "patient-1042")
    print("  (attaching to the 'nurse' leaf instead would be REFUSED: it sits under an OR gate, so\n"
          "   doctors could derive it. See derived_access_risks().)")

    banner("8. INTERNAL extension (minor update): report now also needs 'hipaa_trained'")
    or_node = ct3.tree.transport_nodes()["report"]
    t0 = time.perf_counter()
    ct4, st4, rep = extend_internal_graft(pk, ct3, st3, or_node.id, "hipaa_trained",
                                          tighten=True)
    print(f"  done in {(time.perf_counter() - t0) * 1000:.1f} ms → {rep.note}")
    print(f"  refreshed leaves: {rep.refreshed_leaves}, re-wrapped levels: "
          f"{rep.rewrapped_levels} (file bodies NOT re-encrypted)")
    show_diff(ct3, ct4)
    cloud.put("patient-1042", ct4)
    print("\n  new tree:\n    " + ct4.tree.pretty().replace("\n", "\n    "))
    print()
    try_read("Bob (cardiology nurse)", keys["Bob (cardiology nurse)"], cloud, "patient-1042")
    keys["Bob after HIPAA training"] = keygen(pk, msk, ["nurse", "cardiology", "hipaa_trained"])
    try_read("Bob after HIPAA training", keys["Bob after HIPAA training"], cloud,
             "patient-1042")

    print(f"\nCloud folder: {CLOUD}  (inspect the JSON: no plaintext, no keys)")


if __name__ == "__main__":
    main()
