# Fine-Grained Cloud Access Control using Attribute-Based Encryption (EH-CP-ABE)

A working Python implementation of **Extendable Hierarchical Ciphertext-Policy Attribute-Based
Encryption**, based on Xiao, Li, Huang, Yu and Susilo, *"Attribute-Based Hierarchical Access
Control With Extendable Policy"*, IEEE TIFS 17 (2022), on **BLS12-381** bilinear pairings.
It includes a BSW07 baseline, a cloud demo, an 88-test security and correctness suite, and
benchmarks. The implementation was checked line by line against the paper's Section IV; every
difference is listed and justified in [docs/DESIGN.md §6](docs/DESIGN.md).

> **The idea in one sentence.** The access policy is enforced **by the encryption itself**, not by
> a server checking a list. A hospital can upload one encrypted patient record to an untrusted
> cloud, and a nurse, a doctor and a senior cardiologist each open *exactly* the parts their
> attributes allow, even if the cloud is curious or several users collude.

```
 policy:  @full( @report( @summary(doctor or nurse) and cardiology ) and senior )

 Dr. Alice {doctor, cardiology, senior}  → summary ✅  report ✅  full ✅
 Bob       {nurse, cardiology}           → summary ✅  report ✅  full ⛔
 Carol     {nurse, emergency}            → summary ✅  report ⛔  full ⛔
 Carol + Dave pooling keys               → 🛑 collusion detected
```

## Highlights (measured; see [REPORT.md](REPORT.md))

| | EH-CP-ABE (this work) | BSW07, one ciphertext per file | Gain |
|---|---|---|---|
| Encrypt 10 hierarchical files | **30.0 ms** | 135.5 ms | **4.5× faster** |
| Decrypt all 10 levels | **73.9 ms** | 401.8 ms | **5.4× faster** |
| ABE ciphertext overhead (10 levels) | **3.8 KB** | 22.0 KB | **82.6% smaller** |
| Add a new top-level file to a 10-level ciphertext | **2.5 ms** (external extension) | 34.1 ms (re-encrypt everything) | **13.7× faster, 0 old components touched** |

<sub>AMD Ryzen 5 5500U, Python 3.12, arkworks backend, mean of 5 runs. Reproduce with `make report`.</sub>

## How it works

```
   ┌──────────────────────┐ Setup → PK, MSK
   │ Attribute Authority  │ KeyGen(MSK, {doctor, cardiology}) → SK  (per-user random r)
   └──────────┬───────────┘
              │ SK
 ┌────────────▼───┐ one CT ┌──────────────┐ download ┌──────────┐
 │  Data Owner    │───────▶│ Cloud Server │─────────▶│  Users   │ decrypt the levels
 │ Encrypt/Extend │        │ (untrusted)  │          │          │ their attributes reach
 └────────────────┘        └──────────────┘          └──────────┘
```

1. **One integrated access tree for many files.** Each file is attached to a *transport node*
   (`@label`) of a single policy tree. The secret `s` is Shamir-shared down the tree. Every
   attribute leaf gets *one* pair of components `C_y = g1^{q_y(0)}`, `C'_y = H(attr)^{q_y(0)}`,
   **shared by all files**. That sharing is where the saving comes from.
2. **Per-level keys.** Level `i` (transport node with secret `s_i`) gets `C_i = h^{s_i}`. Its key
   `e(g1,g2)^{α s_i}` → HKDF → a KEK that wraps a random DEK, and the DEK encrypts the file with
   AES-256-GCM.
3. **Decrypt.** Pairings at the leaves give `e(g,g)^{r·q(0)}`, Lagrange interpolation in the
   exponent moves up the tree, and `e(C_i, D) / e(g,g)^{r s_i} = e(g,g)^{α s_i}`. Satisfying a
   higher level also opens the levels below it (the hierarchy).
4. **Extendable policy.**
   * **External extension:** a new, stricter file is placed *above* the whole tree
     (`AND(old_root, extra)`). Old ciphertext components are **byte-for-byte unchanged**.
   * **Internal extension (no update):** an existing internal node becomes a new level, or a new
     branch is grafted under a gate.
   * **Internal extension (minor update):** a gate is tightened (`t`-of-`n` → `t+1`-of-`n+1`).
     Only the leaves under that gate are refreshed and the DEKs are re-wrapped. **File bodies are
     never re-encrypted.**

Full specification with every equation: [docs/DESIGN.md](docs/DESIGN.md).
Beginner-friendly explanation of every concept and edge case:
**[IMPLEMENTATION_NOTES_FOR_BEGINNERS.md](IMPLEMENTATION_NOTES_FOR_BEGINNERS.md)**.

## Quick start

```bash
make venv          # python3 -m venv .venv && pip install -r requirements.txt
make test          # 87 fast tests, about 4 s (make test-all adds the pure-Python backend test)
make demo          # the owner → cloud → users story, with collusion, tampering and 3 extensions
make report        # benchmarks → bench/results/*.csv, *.png, results.md
```

```python
from ehcpabe import setup, keygen, encrypt, decrypt, extend_external

pk, msk = setup()                                             # Attribute Authority
policy = "@full( @report( @summary(doctor or nurse) and cardiology ) and senior )"
ct, owner_state = encrypt(pk, policy, {"summary": b"...", "report": b"...", "full": b"..."})

bob = keygen(pk, msk, ["nurse", "cardiology"])
decrypt(bob, ct)              # {'summary': b'...', 'report': b'...'}

# later: add a board-only audit log WITHOUT touching the existing ciphertext
ct2, owner_state, report = extend_external(pk, ct, owner_state, "board_member", "audit", b"...")
```

**Policy language:** `and`, `or`, `t of (a, b, c)` thresholds, parentheses, `@label( … )` to
mark a level. Attributes are case-insensitive and may contain `_ : . - =`
(for example `dept:cardiology` or `clearance=3`).

## Project structure

```
src/ehcpabe/          the scheme
  pairing.py          BLS12-381 backend (arkworks; pure-Python py_ecc fallback)
  policy.py           policy parser, access tree, symbolic "who can decrypt what" planner
  sss.py              Shamir secret sharing, Lagrange interpolation
  authority.py        Setup, KeyGen
  encrypt.py          hierarchical Encrypt (KEM/DEM)
  decrypt.py          Decrypt (bottom-up plus top-down hierarchy derivation)
  extend.py           external / internal extension, ciphertext diff
  keys.py             PK, MSK, SK, Ciphertext, OwnerState plus JSON serialisation
  symmetric.py        HKDF-SHA256, AES-256-GCM
src/baseline/cpabe_bsw07.py   plain BSW07 CP-ABE (one ciphertext per file) for comparison
demo/cloud_demo.py            end-to-end scenario with a file-system "cloud"
tests/                        correctness, security, extension tests (pytest)
bench/                        bench.py (experiments), plots.py (PNG + tables), results/
docs/DESIGN.md                specification and design decisions
docs/papers/                  downloaded papers and standards, plus the reading list
REPORT.md                     evaluation report
IMPLEMENTATION_NOTES_FOR_BEGINNERS.md   in-depth tutorial on every concept and edge case
```

## Implementation phases

| Phase | Deliverable | Status |
|-------|-------------|--------|
| 1. Understand and design | Reading list and papers ([docs/papers](docs/papers/README.md)); design spec ([docs/DESIGN.md](docs/DESIGN.md)): entities, algorithms, demo hierarchy, extension semantics | ✅ |
| 2. Core scheme | Setup, KeyGen, policy parser (AND/OR/threshold), hierarchical Encrypt, Decrypt, KEM/DEM with AES-GCM, BSW07 baseline | ✅ |
| 3. Extendable policy | External extension, internal attach, internal graft (broaden / tighten), ciphertext diff; shown in `demo/cloud_demo.py` | ✅ |
| 4. Testing and security | 88 pytest tests: correctness (including 100 randomised policy/attribute pairs against a symbolic oracle), unauthorised users, collusion, 10 tampering vectors plus level swap/rename, a malleability attack, invalid points, extension safety | ✅ |
| 5. Performance | Levels 1–10, attributes 5–50, setup/keygen, extension vs re-encryption; 5 repeats; plots and tables ([REPORT.md](REPORT.md)) | ✅ |
| 6. Documentation | This README, REPORT.md, DESIGN.md, beginner notes | ✅ |

## Results

| Encryption time vs levels | Ciphertext size vs levels |
|---|---|
| ![](bench/results/enc_vs_levels.png) | ![](bench/results/size_vs_levels.png) |
| **Decryption time vs levels** | **Extension vs re-encryption** |
| ![](bench/results/dec_vs_levels.png) | ![](bench/results/extension.png) |

Full tables: [bench/results/results.md](bench/results/results.md). Analysis: [REPORT.md](REPORT.md).

## Security properties and how they are tested

| Property | Mechanism | Test |
|----------|-----------|------|
| Fine-grained confidentiality | Without a satisfying attribute set, the blinding `e(g,g)^{r s}` cannot be removed | `test_hospital_levels`, `test_missing_one_attribute_*` |
| Collusion resistance | Per-user randomness `r` is baked into every key component | `test_collusion_*` (Frankenstein keys from 2–3 users) |
| Integrity / CCA-style rejection | HKDF bound to ciphertext id, level label and `C_i`; AES-GCM on both the DEK and the body | `test_tampering_is_detected` (10 vectors), level swap/rename, **homomorphic re-randomisation attack** |
| Invalid-point attacks | Subgroup-checked point decoding | `test_invalid_point_encodings_are_rejected` |
| Safe extension | Old components unchanged; external extension is AND-only, because OR would leak (shown in a test) | `test_external_or_is_refused_and_would_really_leak` |

## Limitations (stated honestly)

* **Not a line-for-line copy of the paper's equations.** The hierarchy, polynomial construction and
  extension algorithms follow the paper. The key form (BSW07's) and the KEM (hashed key instead of
  a masked random GT element, which the pairing library cannot store) differ. Each difference and
  its reason is in [DESIGN.md §6](docs/DESIGN.md).
* The paper's **IND-CCA proof (CBDH, random oracle) is not claimed for this code**, because the KEM
  differs. Rejection of modified ciphertexts comes from the AEAD/KDF layer and is tested, not proved.
* **Gaps in the paper that this code closes:** the owner must keep full polynomials (not only `σ`)
  for internal extension Case 1; and an external-extension root that is not an AND gate would leak
  the old top level. Trees where a level can be derived outside its own policy are refused unless
  you pass `allow_derived_access=True`.
* No **user revocation**, a known weakness of ABE: a revoked user keeps old keys. Mitigations are
  key expiry attributes or re-encryption.
* Policies are **public** (no hidden policies). The authority can decrypt everything (key escrow).
* Tightening a policy does not take access away from users who **already downloaded** an older copy.

## ABAC in IAM products vs cryptographic ABE

Identity platforms implement **ABAC/RBAC** (see NIST SP 800-162): a policy decision point checks
attributes and the server releases the data. That works only while the server is trusted.
**CP-ABE moves the policy into the ciphertext**, so the cloud provider, a stolen backup or a
compromised storage bucket reveals nothing to anyone whose attributes do not match. This project
shows that model, and makes multi-file hierarchies and policy changes cheap.

## References

1. M. Xiao, H. Li, Q. Huang, S. Yu, W. Susilo, "Attribute-Based Hierarchical Access Control With Extendable Policy," *IEEE TIFS* 17, 2022. doi:10.1109/TIFS.2022.3173412
2. S. Wang, J. Zhou, J. K. Liu, J. Yu, J. Chen, W. Xie, "An Efficient File Hierarchy Attribute-Based Encryption Scheme in Cloud Computing," *IEEE TIFS* 11(6), 2016.
3. J. Bethencourt, A. Sahai, B. Waters, "Ciphertext-Policy Attribute-Based Encryption," IEEE S&P 2007.
4. A. Sahai, B. Waters, "Fuzzy Identity-Based Encryption," Eurocrypt 2005.
5. V. Goyal, O. Pandey, A. Sahai, B. Waters, "Attribute-Based Encryption for Fine-Grained Access Control of Encrypted Data," CCS 2006.
6. RFC 9380 (hash to curve), RFC 5869 (HKDF), NIST SP 800-38D (GCM), NIST SP 800-162 (ABAC).

The full reading list with download status is in [docs/papers/README.md](docs/papers/README.md).
