# Reference documents

These are the official documents and papers behind the tools used in this project. You don't
need to read all of them. The "Why read it" column tells you when each one is useful.

---

## 1. Already downloaded (free, in this folder)

| File | What it is (simple words) | Where we use it | Why read it |
|---|---|---|---|
| `RFC2104_HMAC.txt` | The official definition of **HMAC**, the "fingerprint with a secret key" | `MAC()` in `common/crypto.py` | to understand why HMAC is safer than just hashing a key with the message |
| `RFC5869_HKDF.txt` | The official definition of **HKDF**, which turns a raw shared secret into clean keys | `session_key.py` | to understand "salt" and "info" |
| `NIST_SP800-38D_AES-GCM.pdf` | The US government standard for **AES-GCM** (encryption + tamper check) | `secure_channel.py` | to understand why a nonce must never repeat |
| `NIST_FIPS180-4_SHA.pdf` | The US government standard for **SHA-256** (the hash function) | `H()` everywhere | only if you want the internal details of hashing |
| `SEC1_ECC_v2.pdf` | The standard for **elliptic-curve cryptography**: key pairs, ECDH, ECDSA signatures, checking points | `ECKeyPair`, `load_point` | to understand ECC and point validation |
| `ProVerif_Manual.pdf` | The manual of **ProVerif**, another formal checking tool similar to AVISPA | background | to learn how protocol-checking tools think |

---

## 2. Not downloaded (paywalled, or the website was down). Get them from the IIIT library.

| Paper | Why it matters |
|---|---|
| **Harbi et al. 2019**, *Ad Hoc Networks* 94, 101948. doi:10.1016/j.adhoc.2019.101948 | **The main paper** of this project (the MAKA protocol) |
| **Mehmood, Umar, Song 2017**, "ICMDS", *Ad Hoc Networks* 55, 97–106. doi:10.1016/j.adhoc.2016.10.007 | **The old, weak protocol** we attack |
| **Burrows, Abadi, Needham 1990**, "A Logic of Authentication", *ACM TOCS* 8(1) (also DEC SRC Research Report 39) | the original **BAN logic** paper |
| **Dolev, Yao 1983**, "On the security of public key protocols", *IEEE Trans. Information Theory* 29(2) | the original **attacker model** ("the attacker owns the network") |
| **Armando et al. 2005**, "The AVISPA Tool…", CAV 2005, plus the AVISPA user manual and HLPSL tutorial at avispa-project.org | the **AVISPA** tool and its HLPSL language |
| **Nessett 1990**, "A critique of the Burrows, Abadi and Needham logic", *ACM SIGOPS OSR* 24(2) | shows the **limits of BAN logic** (a good interview topic) |
| **Mehmood et al. 2021**, "An Efficient and Secure Session Key Management Scheme in Wireless Sensor Network", *Complexity*, doi:10.1155/2021/6577492 | **free to read in a browser.** Its "related work" section summarises both ICMDS and MAKA. The automatic download was refused, so open it yourself. |
