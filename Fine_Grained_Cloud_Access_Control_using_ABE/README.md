# Fine-Grained Cloud Access Control using Attribute-Based Encryption

This project keeps files safe in the cloud. Each person can open **only the parts they are allowed to open**. The cloud company itself cannot read anything.

It is a working Python version of this research paper:

> Xiao, Li, Huang, Yu, Susilo. *"Attribute-Based Hierarchical Access Control With Extendable Policy."* IEEE Transactions on Information Forensics and Security, 2022.

The scheme is called **EH-CP-ABE**. The name is long. The idea is simple (see below).

The project has a working scheme, a comparison scheme, a demo, 108 tests, and speed tests. I checked my code against the paper. All differences are listed in [docs/DESIGN.md](docs/DESIGN.md), section 6.

---

## The idea in one minute

A hospital stores one patient record in the cloud. The record has 3 parts:

| Part | Who may read it |
|---|---|
| Summary | any doctor or nurse |
| Report | a doctor or nurse **in cardiology** |
| Full record | a **senior** doctor or nurse in cardiology |

We lock the record with a **rule** (a policy). We give each person a key that lists their **attributes** (for example `nurse`, `cardiology`). A key opens a part only if its attributes match the rule. The maths enforces this. No server has to check anything.

```
Rule:  @full( @report( @summary(doctor or nurse) and cardiology ) and senior )

Alice  {doctor, cardiology, senior}  ->  summary YES   report YES   full YES
Bob    {nurse, cardiology}           ->  summary YES   report YES   full NO
Carol  {nurse, emergency}            ->  summary YES   report NO    full NO
Carol and Dave join their keys       ->  BLOCKED (keys of two people cannot be mixed)
```

The paper adds two good things:

1. **Hierarchy.** All 3 parts go into **one** locked package. They share the common work. This saves time and space.
2. **Extendable rule.** Later you can add a new part (for example an audit log) **without locking the old parts again**.

---

## Results

Test machine: AMD Ryzen 5 5500U, Python 3.12. Each number is an average of 5 runs.
"BSW07" is the normal method: one separate lock for each file.

| What I measured (10 levels) | This project | BSW07 per file | Gain |
|---|---|---|---|
| Time to lock 10 files | **30.0 ms** | 135.5 ms | **4.5 times faster** |
| Time to open all 10 files | **73.9 ms** | 401.8 ms | **5.4 times faster** |
| Size of the lock data | **3.8 KB** | 22.0 KB | **82.6% smaller** |
| Add one new top-level file | **2.5 ms** | 34.1 ms (lock everything again) | **13.7 times faster**, and no old data changed |

The paper reports the same kind of gain (about 4.6 times for 10 files). More details are in [REPORT.md](REPORT.md).

| Time to lock vs levels | Size vs levels |
|---|---|
| ![](bench/results/enc_vs_levels.png) | ![](bench/results/size_vs_levels.png) |
| **Time to open vs levels** | **Adding a file vs locking again** |
| ![](bench/results/dec_vs_levels.png) | ![](bench/results/extension.png) |

---

## How to run it

```bash
make venv      # make a Python environment and install what is needed
make test      # run 107 fast tests (about 4 seconds)
make demo      # run the hospital story: attacks, blocks, and 3 extensions
make report    # run the speed tests and draw the graphs
```

A short example in Python:

```python
from ehcpabe import setup, keygen, encrypt, decrypt, extend_external

pk, msk = setup()                                     # the authority makes the main keys
rule = "@full( @report( @summary(doctor or nurse) and cardiology ) and senior )"
ct, owner_state = encrypt(pk, rule, {"summary": b"...", "report": b"...", "full": b"..."})

bob = keygen(pk, msk, ["nurse", "cardiology"])        # the authority gives Bob a key
decrypt(bob, ct)                                      # Bob gets summary and report only

# later: add a board-only audit log. The old data does not change.
ct2, owner_state, info = extend_external(pk, ct, owner_state, "board_member", "audit", b"...")
```

**Rule language:** use `and`, `or`, brackets, and `2 of (a, b, c)` for "any 2 of these 3". Write `@name( ... )` to mark one file level. Attribute names are not case sensitive. They may contain `_ : . - =`.

---

## How it works (short version)

1. **Authority.** One trusted party makes the main keys. It gives each user a secret key. Every user key has its own random number. This is why two users cannot join their keys.
2. **Data owner.** The owner writes the rule and locks the files. The rule becomes a tree. A secret number is split along the tree (Shamir secret sharing). Each attribute in the rule gets one piece of lock data. **All files share these pieces.** That is the saving.
3. **Each file** gets its own random AES key. That key is locked with the maths of the scheme. The file itself is locked with AES-GCM. AES-GCM also detects any change to the data.
4. **User.** The user combines the pieces for the attributes they have. If the attributes match the rule, the key comes out and the file opens. If not, nothing comes out.
5. **Extension.** The owner keeps a private note (the *owner state*). With it, the owner can add new files later:
   - **External:** add a stricter level above the whole tree. Nothing old changes.
   - **Internal, no update:** turn an old tree node into a new level, or add a new branch.
   - **Internal, small update:** make a gate stricter. Only the lock data under that gate is renewed. File data is never locked again.

Details: [docs/DESIGN.md](docs/DESIGN.md).
A very simple guide with all the edge cases: **[IMPLEMENTATION_NOTES_FOR_BEGINNERS.md](IMPLEMENTATION_NOTES_FOR_BEGINNERS.md)**.

---

## Folder map

```
src/ehcpabe/        the scheme itself
  pairing.py        the maths engine (BLS12-381 curve)
  policy.py         reads the rule, builds the tree, checks who can open what
  sss.py            secret splitting (Shamir) and joining (Lagrange)
  authority.py      Setup and KeyGen
  encrypt.py        locking files
  decrypt.py        opening files
  extend.py         adding new files later
  keys.py           key and ciphertext types, save and load as JSON
  symmetric.py      AES-GCM and HKDF
src/baseline/       the normal BSW07 method, for comparison
demo/cloud_demo.py  the hospital story
tests/              108 tests
bench/              speed tests, graphs, results
docs/DESIGN.md      the design, and the differences from the paper
docs/papers/        reading list
REPORT.md           the test results
```

## What I did, phase by phase

| Phase | Work | Done |
|---|---|---|
| 1. Study and design | reading list, design notes | yes |
| 2. Core scheme | Setup, KeyGen, rule reader, lock, open, BSW07 baseline | yes |
| 3. Extendable rule | external and internal extension, demo | yes |
| 4. Testing | 108 tests: correct access, wrong users, joined keys, changed data, extensions | yes |
| 5. Speed | levels 1 to 10, attributes 5 to 50, extension cost, graphs | yes |
| 6. Documents | this README, REPORT, DESIGN, beginner notes | yes |

## What it protects against, and the tests

| Safety goal | How | Test |
|---|---|---|
| Only the right people read a file | the maths needs matching attributes | `test_hospital_levels` |
| Users cannot join keys | each user key has its own random number | `test_collusion_*` |
| Changed data is caught | AES-GCM checks every file and key | `test_tampering_is_detected` |
| Bad curve points are rejected | every point is checked when loaded | `test_invalid_point_encodings_are_rejected` |
| Adding files stays safe | external extension must use AND (OR would leak the old top file) | `test_external_or_is_refused_and_would_really_leak` |

## Limits (please read)

- **This is not an exact copy of the paper's equations.** The tree, the secret splitting, and the extension steps follow the paper. Two parts differ: the user key form and the way the file key is hidden. The reasons are in [docs/DESIGN.md](docs/DESIGN.md), section 6.
- **The paper's security proof is not claimed for this code,** because one part differs. Changed data is still caught by the tests, but that is a test result, not a proof.
- **Two gaps in the paper are fixed here.** The owner must keep the full polynomials, not only the secret numbers. And a new top gate that is not AND would leak the old top file. This code also refuses any rule where someone could open a level without meeting that level's own rule (unless you pass `allow_derived_access=True`).
- **No user removal (revocation).** A user who already has a key keeps it. This is a known weak point of ABE.
- **The rule is public.** Anyone can see which attributes are needed.
- **The authority can open everything.**
- **Making a rule stricter does not hurt old copies.** Someone who already downloaded the old package keeps the old access.

## ABAC in products vs this project

Identity and access management products use ABAC or RBAC. A **server** checks your attributes and then gives you the data. That is fine while the server is trusted.

With CP-ABE the **rule is inside the locked data**. Even if the storage is stolen or the cloud company is bad, people without the right attributes learn nothing. This project shows that idea, and makes many-file hierarchies and rule changes cheap.

## References

1. Xiao, Li, Huang, Yu, Susilo. Attribute-Based Hierarchical Access Control With Extendable Policy. IEEE TIFS 17, 2022.
2. Wang, Zhou, Liu, Yu, Chen, Xie. An Efficient File Hierarchy Attribute-Based Encryption Scheme in Cloud Computing. IEEE TIFS 11(6), 2016.
3. Bethencourt, Sahai, Waters. Ciphertext-Policy Attribute-Based Encryption. IEEE S&P 2007.
4. Sahai, Waters. Fuzzy Identity-Based Encryption. Eurocrypt 2005.
5. Goyal, Pandey, Sahai, Waters. Attribute-Based Encryption for Fine-Grained Access Control of Encrypted Data. CCS 2006.
6. RFC 9380, RFC 5869, NIST SP 800-38D, NIST SP 800-162.

Full reading list: [docs/papers/README.md](docs/papers/README.md).
