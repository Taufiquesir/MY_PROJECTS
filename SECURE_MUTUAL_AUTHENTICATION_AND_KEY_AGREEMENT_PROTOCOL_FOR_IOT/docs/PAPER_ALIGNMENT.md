# Paper alignment: what came from the paper, and what I built myself

**Please read this if you get the full paper.** It tells you exactly which parts of this project
follow the paper, and which parts are my own design.

---

## 1. The two papers

| Role | Paper | Link |
|---|---|---|
| **Main paper** (the new protocol, MAKA) | Y. Harbi, Z. Aliouat, A. Refoufi, S. Harous, A. Bentaleb, "Enhanced authentication and key management scheme for securing data transmission in the internet of things", *Ad Hoc Networks* 94 (2019) 101948 | [doi:10.1016/j.adhoc.2019.101948](https://doi.org/10.1016/j.adhoc.2019.101948) |
| **Old paper** (the weak protocol, ICMDS) | A. Mehmood, M. M. Umar, H. Song, "ICMDS: Secure inter-cluster multiple-key distribution scheme for wireless sensor networks", *Ad Hoc Networks* 55 (2017) 97–106 | [doi:10.1016/j.adhoc.2016.10.007](https://doi.org/10.1016/j.adhoc.2016.10.007) |

**Why I don't have them:** both papers are **closed access**, which means you must pay or use a
university login to read them. My automatic downloads were refused by the publisher (error
"403 Forbidden"). So the PDFs are **not** in `docs/references/`.

---

## 2. What I could confirm (from the public summary and from papers that cite it)

| Fact | Used in this project? |
|---|---|
| Setting: IoT / wireless sensor networks with base station, cluster heads and sensors | ✔ yes: BS / CH / SN |
| The old protocol is ICMDS (Mehmood et al. 2017) | ✔ yes: `old_scheme` copies its reported problems |
| ICMDS has 5 problems: replay, DoS, impersonation, no mutual authentication, no session key | ✔ yes: one attack script per problem (plus a data-tampering attack) |
| The new protocol uses elliptic-curve cryptography (ECC) and is called MAKA | ✔ yes: P-256 and ECDH |
| MAKA has 5 steps: initialization, key generation, node registration, node authentication, session key agreement | ✔ yes: one code file per step |
| The paper checks MAKA with BAN logic and AVISPA | ✔ yes: `formal/ban_logic_proof.md` and `formal/avispa/` |

---

## 3. What I built myself (NOT from the paper)

* The **exact message contents** of both protocols: which fields, in which order, and what goes
  inside each hash or MAC.
* ICMDS details, such as the size of the key pool.
* My technical choices: HMAC-SHA-256, HKDF, AES-GCM, the P-256 curve, a 2-second time limit, the
  "already seen" memory, and the formats of the revocation and key-update messages.

**How I designed them:** each part is built to fix exactly one of the confirmed problems.

**What this means for you:**
* The time and size numbers in `bench/results/` describe **this code**, not the paper's tables.
* In an interview or on your resume, say **"a MAKA-style protocol based on Harbi et al. 2019"**.
  Do **not** say "the exact formulas from the paper".

---

## 4. Step-by-step checklist for when you get the PDFs

1. **Download** both papers using the IIIT Hyderabad network, VPN or library.
   Save them as `docs/references/Harbi2019_MAKA.pdf` and `docs/references/Mehmood2017_ICMDS.pdf`.
2. **Old protocol:** copy every ICMDS message into `docs/design.md` (section 2), then change
   `src/iotauth/old_scheme/entities.py` to match. Keep every weakness that Harbi et al. describe,
   because the attacks must still work.
3. **New protocol:** from the Harbi paper, copy the notation table, each step and every message:
   * the MAC and hash formulas go into `src/iotauth/enhanced_scheme/messages.py`. **All formulas
     live in this one file.**
   * the session-key formula goes into `session_key.py`;
   * the registration values go into `registration.py`.
4. **Formal files:** update `formal/avispa/enhanced.hlpsl` and `formal/ban_logic_proof.md` to the
   paper's messages.
5. **Re-run everything:** `make all`. It runs the tests, attacks, formal check, speed test and demo.
   Then update the numbers in `README.md` and `REPORT.md`.
6. **Compare** your measured costs with the paper's comparison table. Papers often count
   operations like "2 T_ecm + 5 T_h", meaning 2 elliptic-curve multiplications plus 5 hashes.
