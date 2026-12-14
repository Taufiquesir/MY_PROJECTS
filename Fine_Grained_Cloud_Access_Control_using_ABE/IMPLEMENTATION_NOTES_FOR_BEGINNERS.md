# Implementation Notes for Beginners
### Fine-Grained Cloud Access Control with Attribute-Based Encryption (EH-CP-ABE), from zero

These notes assume **no cryptography background**. Every keyword is explained the first time it
appears, every formula has a "why", and every part of the code is mapped to the math. At the end
there are ready-made explanations (30 seconds, 2 minutes, 10 minutes) and interview answers, so
you can teach this to someone else.

**How to read:** Parts 1–4 are the theory (read them in order). Part 5 maps the code. Part 6 is
the edge-case catalogue. Parts 7–9 cover tests, benchmarks and how to explain the project.
Part 10 is a glossary to come back to whenever a word is unclear.

---

## Table of contents

1. [The problem in plain words](#1-the-problem-in-plain-words)
2. [Foundations](#2-foundations)
   2.1 Encryption basics · 2.2 Hashes, KDFs, random oracles · 2.3 Modular arithmetic and groups ·
   2.4 Elliptic curves · 2.5 Bilinear pairings · 2.6 Secret sharing and Lagrange ·
   2.7 Access policies and access trees
3. [Attribute-Based Encryption (CP-ABE / BSW07)](#3-attribute-based-encryption-cp-abe--bsw07)
4. [Hierarchy and extension (FH-CP-ABE → EH-CP-ABE)](#4-hierarchy-and-extension-fh-cp-abe--eh-cp-abe)
   4.5 [What the paper says, and where this code differs](#45-what-the-paper-says-and-where-this-code-differs)
5. [Code walkthrough, file by file](#5-code-walkthrough-file-by-file)
6. [Edge cases catalogue](#6-edge-cases-catalogue)
7. [The tests, and what each one proves](#7-the-tests-and-what-each-one-proves)
8. [Reading the benchmarks](#8-reading-the-benchmarks)
9. [How to explain this to others (+ interview Q&A)](#9-how-to-explain-this-to-others)
10. [Glossary](#10-glossary)
11. [Self-check exercises](#11-self-check-exercises)

---

## 1. The problem in plain words

A hospital keeps patient records in the **cloud** (someone else's servers, such as AWS or Google
Cloud). Three kinds of information exist for each patient:

| Level | File | Who should read it |
|-------|------|--------------------|
| Low | Discharge **summary** | any doctor or nurse |
| Middle | Diagnosis **report** | doctors/nurses **in cardiology** |
| High | **Full record** (genetics, psychiatry) | **senior** cardiology doctors/nurses |

**Problem 1: the cloud is not trusted.** The cloud company's admins, a hacker inside the cloud,
or a leaked backup must not reveal the data. So the data must be **encrypted** *before* upload.

**Problem 2: who gets the key?** With normal encryption, one key opens the file. Either
everybody shares that key (then a nurse can read the full record), or the hospital encrypts a
separate copy for every user (thousands of copies, and every new employee means re-encrypting
everything).

**Attribute-Based Encryption (ABE)** solves this. The file is encrypted under a **policy** such as
`(doctor or nurse) and cardiology`. Each user gets a key that describes their **attributes**,
such as `{nurse, cardiology}`. A key opens a file **if and only if its attributes satisfy the
file's policy**. The check happens **inside the math**: no server decides, so even a malicious
cloud cannot cheat.

**Problem 3: hierarchy wastes work.** The three files above have *nested* policies: the
"report" policy contains the "summary" policy, and the "full" policy contains the "report"
policy. Ordinary ABE (one ciphertext per file) repeats the shared parts three times.
**Hierarchical ABE (FH-CP-ABE, 2016)** encrypts all three files in **one** ciphertext that shares
the common parts.

**Problem 4: policies change.** Next month the hospital adds an "audit log" for board members,
or decides the report now also needs `hipaa_trained`. Re-encrypting everything is expensive.
**EH-CP-ABE (2022, the paper this project implements)** adds **extendable policies**: new
levels can be added *without touching* the old ciphertext, or with only a *small* update.

> **One-line summary:** *Encrypt many related files once, so each user can open exactly the
> layers their attributes allow, and add new layers later without re-encrypting.*

---

## 2. Foundations

### 2.1 Encryption basics

* **Plaintext**: the readable data (`"Patient is stable"`).
* **Ciphertext**: the scrambled version that is safe to store anywhere.
* **Key**: the secret that turns ciphertext back into plaintext.
* **Symmetric encryption**: the *same* key encrypts and decrypts. Example: **AES** (Advanced
  Encryption Standard). It is very fast, so it is used for the actual file contents.
* **Asymmetric (public-key) encryption**: a **public key** encrypts and a different **private
  key** decrypts (RSA, ElGamal). ABE is a fancy kind of public-key encryption: the public key
  `PK` encrypts and attribute keys `SK` decrypt.
* **Hybrid encryption (KEM/DEM)**: public-key math is slow and can only encrypt small numbers.
  So we **use public-key crypto to protect a random symmetric key**, and that symmetric key
  encrypts the big file.
  * **KEM** (*Key Encapsulation Mechanism*): the part that produces and protects a key (here, the
    ABE part).
  * **DEM** (*Data Encapsulation Mechanism*): the part that encrypts the data with that key
    (here, AES-GCM).
* **DEK** (*Data Encryption Key*): the random AES key that encrypts a file.
* **KEK** (*Key Encryption Key*): a key whose only job is to encrypt ("wrap") another key.
  **Wrapping** a key simply means encrypting a key with another key.

**AES-GCM and AEAD.** GCM (*Galois/Counter Mode*) is a way of using AES that gives
**AEAD** (*Authenticated Encryption with Associated Data*):
* **Authenticated**: besides the ciphertext, GCM outputs a 16-byte **tag** (a cryptographic
  checksum). If even **one bit** of the ciphertext is changed, decryption **fails** instead of
  returning garbage. This is how we detect tampering.
* **Associated data (AAD)**: extra *unencrypted* information (here: the ciphertext id, level name
  and file name) that is also protected by the tag. If someone changes the file name, the tag
  fails.
* **Nonce** (*number used once*): 12 random bytes given to GCM. **Edge case:** reusing a nonce
  with the same key completely breaks GCM. We avoid that because every DEK/KEK is fresh and
  random, and the nonce is random too (see `symmetric.py`).

### 2.2 Hashes, KDFs, random oracles

* **Hash function** (SHA-256): turns any input into a fixed-size "fingerprint" (32 bytes). It is
  one-way (you can't reverse it), and nobody can find two inputs with the same hash.
* **KDF** (*Key Derivation Function*): turns "some secret material" into a proper uniform key.
  We use **HKDF** (RFC 5869). Why? The ABE math produces a huge algebraic object (a GT element,
  576 bytes). Using it directly as an AES key would be wrong (wrong size, structured), so we hash
  it into a 32-byte key.
  * `salt`: extra randomness/context (we use the ciphertext id).
  * `info`: a label that separates different uses (we use `"EHCPABE/v1/kek" | level | C_i`).
    This is **domain separation**: the same secret used in two places produces two unrelated
    keys.
* **Hash-to-curve**: a special hash whose output is an **elliptic-curve point** instead of bytes
  (RFC 9380). We use it for `H(attribute)`: the word `"cardiology"` becomes a point in the group
  G2.
* **Random Oracle Model (ROM)**: a proof technique. "We pretend the hash function is a perfect
  random function that everyone can query." Real hashes are not *perfectly* random, so a ROM proof
  is slightly weaker than a "standard model" proof, but it is widely accepted. The paper proves
  security in the ROM.

### 2.3 Modular arithmetic and groups

* **mod**: remainder after division. `17 mod 5 = 2`. Clock arithmetic: 10 o'clock + 5 hours =
  3 o'clock, which is `(10 + 5) mod 12`.
* **Prime** `p`: divisible only by 1 and itself. Working **mod a prime** is special: every
  non-zero number has an **inverse** (a number that multiplies to 1).
  Example mod 11: `2 · 6 = 12 = 1 (mod 11)`, so `2⁻¹ = 6`. That is how we "divide" mod p.
* **Zr** (also written Zp): the numbers `{0, 1, …, r-1}` with + and × mod `r`. Our `r` is a
  255-bit prime (the order of BLS12-381). All the random secrets (`α, β, r, s`) live here.
  `Zr*` means "Zr without 0".
* **Group**: a set with one operation that can be combined and undone. Cryptography uses
  **cyclic groups of prime order**: there is a **generator** `g`, and every element is
  `g, g², g³, …, g^r = 1`. The number of elements, `r`, is the **order**.
* **Discrete logarithm problem (DLP)**: given `g` and `g^x`, find `x`. In the groups we use this is
  **infeasible**, even for all the computers on Earth. That one-way property is the foundation.
  We can compute `g^x` quickly (square-and-multiply), but we can't go back.
* **Notation warning:** papers write groups *multiplicatively* (`g^a · g^b = g^(a+b)`), and the
  code (and elliptic curve libraries) write them *additively* (`a·P + b·P = (a+b)·P`). They are
  **the same thing**. In code, `grp.g1_mul(P, k)` means "P to the power k" in paper notation.

### 2.4 Elliptic curves

An **elliptic curve** is the set of points `(x, y)` satisfying `y² = x³ + b` over a finite field.
You can "add" two points (a geometric rule), so the points form a **group**. **Scalar
multiplication** `k·P` (P added to itself k times) is fast, and reversing it (the discrete log)
is infeasible.

* **BLS12-381**: the specific **pairing-friendly** curve we use. It is the curve used by
  Ethereum 2, Zcash and Filecoin, with about **128-bit security**: breaking it needs about 2¹²⁸
  operations.
* It has **two** groups of points, **G1** (on the curve over Fp, 48-byte compressed points) and
  **G2** (on a "twisted" curve over Fp², 96-byte points), plus a target group **GT** (elements of
  Fp¹², 576 bytes). All three have the same prime order `r`.
* **Compressed point**: we store only `x` and one bit for which `y`, which halves the size.
* **Subgroup / cofactor / invalid-point attack**: the curve contains more points than our
  prime-order group. If an attacker gives us a point *outside* the right subgroup, the math can
  leak secrets. **Edge case handled:** every point we load is checked to be on the curve **and**
  in the prime-order subgroup (`pairing.py: g1_from_bytes`), otherwise `ValueError` is raised.
  Test: `test_invalid_point_encodings_are_rejected`.

### 2.5 Bilinear pairings, the magic ingredient

A **pairing** is a function `e : G1 × G2 → GT` with one magic property, **bilinearity**:

```
e(g1^a, g2^b) = e(g1, g2)^(a·b)
```

You can move exponents *across* the pairing and they multiply. Also `e(g1, g2) ≠ 1`
(**non-degenerate**) and it is efficient to compute (~1 ms here).

**Toy intuition ("exponent world").** Pretend each group element is just its exponent:
`g1^a` is "a", `g2^b` is "b". Then the pairing multiplies them: `e(a, b) = a·b` (in GT). Inside
G1 or G2 you can only **add** exponents (multiply elements). The pairing gives you **one
multiplication**. ABE uses exactly that one multiplication to combine the ciphertext's secret
(`s`) with the key's secret (`r`).

**Why does ABE need a pairing?** The ciphertext contains `g^s` hidden inside, and the key contains
`g^r`-type parts. Decryption must compute `e(g,g)^(α·s)`, a value that depends on secrets from
**both** sides. Without a pairing there is no way to "multiply" two hidden exponents.

**Pairing types:**
* **Type-1 (symmetric)**: `G1 = G2`. The original BSW07 paper used this. Those curves are now
  considered slow or weak at high security levels.
* **Type-3 (asymmetric)**: `G1 ≠ G2` and there is no efficient map between them. BLS12-381 is
  Type-3. **Consequence for our code:** every pairing must take one G1 element and one G2
  element. We had to *decide* which group each component lives in so that the formulas still
  cancel. Ciphertext leaves: `C_y ∈ G1`, `C'_y ∈ G2`. Key parts: `D, D_j ∈ G2`, `D'_j ∈ G1`.

**BDH assumption** (*Bilinear Diffie–Hellman*): given `g^a, g^b, g^c`, it is infeasible to compute
`e(g,g)^(abc)`. With a pairing you can get `e(g,g)^(ab)` (pair `g^a` with `g^b`), but not the
third factor. ABE's security proof reduces to this: "if you could break the ABE, you could
solve BDH".

### 2.6 Secret sharing and Lagrange interpolation (the heart of ABE)

**Shamir secret sharing (t-of-n threshold).** To split a secret `S` among `n` people so that any
`t` of them can recover it, but `t-1` learn **nothing**:
1. Pick a random polynomial of degree `t-1` with `q(0) = S`: `q(x) = S + a1·x + … + a_{t-1}·x^{t-1}`.
2. Give person `i` the **share** `q(i)`.
3. Any `t` points determine a degree-`t-1` polynomial uniquely (two points determine a line,
   three determine a parabola…), so `t` people can rebuild `q` and read `q(0)`.
   With `t-1` points, **every** value of `q(0)` is equally possible, so you learn nothing.

**Worked example (mod 11, t = 2).** Secret `S = 7`, random `a1 = 3`, so `q(x) = 7 + 3x mod 11`.
Shares: `q(1) = 10`, `q(2) = 13 mod 11 = 2`, `q(3) = 16 mod 11 = 5`.

**Lagrange interpolation** recovers `q(0)` from shares `(1, 10)` and `(3, 5)`:

```
L₁(0) = (0 − 3)/(1 − 3) = (−3)/(−2) = 3 · 2⁻¹ = 3 · 6 = 18 = 7  (mod 11)
L₃(0) = (0 − 1)/(3 − 1) = (−1)/2     = −6           = 5  (mod 11)
q(0)  = 10·7 + 5·5 = 95 = 7  (mod 11)   ✔  the secret
```

**Lagrange "in the exponent".** In ABE the user never sees the shares themselves, only
`X^(share)` for some group element `X`. That's fine, because interpolation is linear:

```
(X^10)^7 · (X^5)^5 = X^(70 + 25) = X^95 = X^7    ← the secret, still "in the exponent"
```

This is `_interpolate()` in `decrypt.py`: it raises each GT value to its Lagrange coefficient and
multiplies them.

**Edge cases:** the x-coordinates must be **distinct** (otherwise `xi − xj = 0` has no inverse,
and `lagrange_coeffs` raises `ValueError`), and **0 is never a child index** (0 is where the
secret lives; children are numbered 1..n).

### 2.7 Access policies and access trees

* **Attribute**: a property of a user (`doctor`, `cardiology`, `clearance=3`).
* **Policy / access structure**: a rule over attributes, e.g. `(doctor or nurse) and cardiology`.
* **Access tree**: the policy drawn as a tree.
  * **Leaves** = attributes.
  * **Internal nodes** = **threshold gates** "`t` of `n` children must be satisfied":
    **AND** = `n`-of-`n`, **OR** = `1`-of-`n`, plus general thresholds like `2 of (a, b, c)`.
* **Satisfying** a tree: a leaf is satisfied if you have that attribute; a gate is satisfied if at
  least `t` of its children are.
* **Monotone**: having *more* attributes never hurts. ABE supports only monotone policies, so
  `not intern` is impossible directly. (A workaround is to issue a `non_intern` attribute.)
* **LSSS** (*Linear Secret Sharing Scheme*): a matrix form of the same idea, used by Waters 2011.
  Trees are easier to read; FH-CP-ABE uses trees, so we do too.

**How a tree shares a secret (top-down).** The root gets the secret `s` as `q_root(0)`. Each gate
with threshold `t` gets a polynomial of degree `t − 1`. **Child number i gets `q_parent(i)` as
its own secret** and shares it further. Leaves end up with a share `q_leaf(0)`. Satisfying the
tree means you can climb back up with Lagrange interpolation, gate by gate, to `s`.

---

## 3. Attribute-Based Encryption (CP-ABE / BSW07)

### 3.1 The family tree

| Year | Scheme | Idea |
|------|--------|------|
| 2001 | **IBE** (Boneh–Franklin) | Your **identity** (email) *is* your public key |
| 2005 | **Fuzzy IBE** (Sahai–Waters) | Decrypt if your identity is *close enough*; this is where ABE starts |
| 2006 | **KP-ABE** (Goyal–Pandey–Sahai–Waters) | **Policy in the KEY**, attributes on the ciphertext |
| 2007 | **CP-ABE / BSW07** (Bethencourt–Sahai–Waters) | **Policy in the CIPHERTEXT**, attributes in the key |
| 2016 | **FH-CP-ABE** (Wang et al.) | Many hierarchical files in one ciphertext |
| 2022 | **EH-CP-ABE** (Xiao et al.) | Hierarchical **plus extendable** policies; IND-CCA |

**KP-ABE vs CP-ABE** (a classic interview question):

| | KP-ABE | CP-ABE |
|---|---|---|
| Ciphertext labelled with | a set of attributes ("this log is from `server7`, `2024`") | a **policy** ("doctor and cardiology") |
| Key labelled with | a **policy** ("logs from server7 in 2024") | a set of attributes ("I am doctor, cardiology") |
| Who decides access? | the **key issuer** | the **data owner** (encryptor) |
| Good for | audit logs, pay-TV | **cloud data sharing**, the owner controls who reads |

### 3.2 The four algorithms (as implemented; Type-3 version)

**Setup** (Attribute Authority, once): pick random `α, β`.
```
PK  = ( h = g1^β ,  g1^α )      and Y = e(g1, g2)^α can be derived from it
MSK = ( α , β )                 (kept secret by the authority)
```

**KeyGen** (Authority, per user with attribute set S): pick a random **r for this user**.
```
D    = g2^((α + r)/β)
for each attribute j in S:  pick random r_j
D_j  = g2^r · H(j)^(r_j)
D'_j = g1^(r_j)
```

**Encrypt** (Owner): pick a random secret `s`, share it down the tree (§2.7).
```
for every leaf y with attribute att(y) and share q_y(0):
     C_y  = g1^(q_y(0))           C'_y = H(att(y))^(q_y(0))
C   = h^s = g1^(β·s)
key = KDF( Y^s ) = KDF( e(g1,g2)^(α·s) )   → used to encrypt the file
```

**Decrypt** (User):
1. **At each leaf** whose attribute the user has:
   ```
   e(C_y, D_j) · e(−D'_j, C'_y)
     = e(g1^q, g2^r · H^(r_j)) · e(g1^(−r_j), H^q)
     = e(g1,g2)^(r·q) · e(g1,H)^(q·r_j) · e(g1,H)^(−r_j·q)
     = e(g1,g2)^(r·q_y(0))                 ← the H terms cancel!
   ```
2. **Climb the tree** with Lagrange in the exponent → `A = e(g1,g2)^(r·s)` at the root.
3. **Unblind**:
   ```
   e(C, D) = e(g1^(βs), g2^((α+r)/β)) = e(g1,g2)^(s(α+r)) = e(g1,g2)^(αs) · e(g1,g2)^(rs)
   e(C, D) / A = e(g1,g2)^(α·s)      ← the file key's source. Done.
   ```
   The `β` cancels (`β · 1/β`), and the user's `r` cancels (divided out by `A`).

### 3.3 Why collusion fails (the most important security idea)

Alice has `{doctor}`, Bob has `{cardiology}`. The policy is `doctor AND cardiology`. Neither can
decrypt alone. **Can they combine keys?**

* From Alice's leaf: `e(g,g)^(r_A · q₁)`. From Bob's leaf: `e(g,g)^(r_B · q₂)`.
* Interpolating gives `e(g,g)^(r_A·q₁·L₁ + r_B·q₂·L₂)`. That is **not** `e(g,g)^(r·s)` for any
  single `r`, because the two values are "blinded" with different randomness.
* Unblinding needs `e(C, D_A) = e(g,g)^(αs + r_A·s)`, i.e. it needs `e(g,g)^(r_A·s)` with Alice's
  `r_A` everywhere. The mixed value doesn't match, so they get a garbage key, and **AES-GCM
  rejects it** (`IntegrityError`).

**Analogy:** every user's key is "painted" with their own secret colour `r`. To open the box, all
pieces of paint you use must be the **same colour**. Pieces from two people never match.

Test: `test_collusion_two_users_mix_components` tries all three users' `D` with pooled
components.

### 3.4 Security notions (at interview depth)

* **IND-CPA** (*indistinguishability under chosen-plaintext attack*): the attacker picks two
  messages, gets the encryption of one, and can't tell which one (better than a coin flip). This
  implies the encryption must be **randomised**: the same file encrypted twice gives different
  ciphertexts. Test: `test_ciphertext_contains_no_plaintext_and_is_randomised`.
* **IND-CCA** (*chosen-ciphertext attack*): same game, but the attacker may also ask for
  decryptions of **any other** ciphertext. That is stronger, and it defeats "tweak the ciphertext
  and see what happens" attacks. A scheme is **malleable** if you can modify a ciphertext into a
  related valid one. Pure BSW07 is malleable (CPA only), and IND-CCA schemes are not.
* **What this code does:** the pairing part is BSW07-style (CPA). On top, every key is derived
  with HKDF **bound to the ciphertext id, level and C_i**, and everything is checked by AES-GCM
  tags. So **every** modification we could think of is rejected, including a clever
  **homomorphic re-randomisation** (the attacker turns the encryption under `s` into one under
  `s + t`). Test: `test_homomorphic_rerandomisation_attack_is_caught`. The paper's formal
  IND-CCA proof (random oracle model, CBDH assumption, Theorem 1) is **not** re-proved here, and
  because our KEM differs slightly from the paper's (§4.5), it is not claimed for this code. Say
  this honestly in interviews.
* **"Selective" vs "adaptive"** security, and the **generic group model**: proof-technique details.
  BSW07 is proven in the generic group model (it assumes the attacker only uses group operations).

---

## 4. Hierarchy and extension (FH-CP-ABE → EH-CP-ABE)

### 4.1 Integrated access tree and transport nodes

Instead of three trees, draw **one** tree and **mark** the node where each file's policy is
complete. Those marked nodes are **transport nodes**, written `@label(...)` in our policy
language:

```
@full( @report( @summary(doctor or nurse) and cardiology ) and senior )

                 @full  AND(2/2)
                 ┌──────┴────────────┐
           @report AND(2/2)        senior
           ┌──────┴──────┐
     @summary OR(1/2)  cardiology
       ┌───┴───┐
    doctor   nurse
```

* The secret is shared top-down **once**. Every node `x` has its own secret `q_x(0)`. Level `i`
  uses the secret of its transport node: `s_i = q_{tx_i}(0)`.
* **Leaf components are computed once and shared by all levels.** Here: 4 leaves instead of
  2 + 3 + 4 = 9 with separate ciphertexts. **That is the whole efficiency gain.**
* Per level we add only: `C_i = h^(s_i)`, a wrapped DEK, and the encrypted file.

### 4.2 The hierarchy property (and its subtle edge case)

Decrypting level `i` needs `e(g,g)^(r·s_i)` at its transport node. There are two ways to get it:

1. **Bottom-up**: you satisfy the subtree under `tx_i` (the normal way).
2. **Top-down (hierarchy derivation)**: if you satisfy a **parent gate**, you know `t` points of
   its polynomial, so you know the **whole polynomial** and can evaluate it at *any* child index,
   including children you did **not** satisfy.

Way 2 gives *"whoever can read the higher level can also read the lower levels under it"*, which
is exactly what a hierarchy should do. Our decryptor implements both ways (`policy.make_plan` +
`decrypt._Evaluator`). Our symbolic oracle `accessible_levels()` predicts the result, and a
random test checks that the crypto matches the prediction 100 times.

**Edge case: the effective policy can be broader than you think.**
```
@top( 2 of ( @low(x and y), a, b ) )
```
A user with `{a, b}` satisfies `top` (2 of 3), so they know `top`'s polynomial and can derive
`low` **without having x and y**. This is mathematically unavoidable with tree secret sharing.
**This is now checked for you.** `derived_access_risks(tree)` lists every level that has a
non-AND gate (`t < n`) above it, because only AND gates are safe: satisfying an AND gate means
satisfying *all* its children. `encrypt()` and the extension functions **raise** an error for such
trees, unless you pass `allow_derived_access=True` to say "yes, I want that wider access".
Rule of thumb: build hierarchies as `higher = AND(lower, extra)`.
Tests: `test_derived_access_is_refused_by_default`, `test_downward_derivation_through_threshold_gate`.

*Why the paper does not worry:* its Decrypt only evaluates the subtree of the level you ask for,
bottom-up. But a user can always do the extra interpolation by hand (it is just maths), so the
safe design is to make the written policy equal to what the maths allows.

### 4.3 Extension: adding data later

The **owner state** (`OwnerState`) is what the owner keeps privately after encrypting: every
node's polynomial (so it knows every `q_x(0)`) and every level's DEK. **It is as sensitive as a
master key for that ciphertext.** Never upload it.

#### (a) External extension: add a stricter level ABOVE everything (no update)
```
new_root = AND( old_root , extra_policy )      labelled @audit
```
* Choose a degree-1 polynomial with `q(1) = s_old` (the old root's secret, from the owner state)
  and a random `q(0) = s_new`. Share `extra_policy` from `q(2)`.
* Upload only: the new leaves, the new `C`, the wrapped DEK and the encrypted file.
* **Old components are byte-for-byte unchanged** (`diff_ciphertexts` shows 0 changed).
* **The paper allows any threshold `k_R` for the new root. This code allows only AND (`k_R = n`).**
* **Why AND only? A real attack.** If the new root were `OR(old_root, intern)`, an OR polynomial
  is a constant, so `s_new = s_old`. An intern satisfies the OR, learns that constant, and **reads
  the old top-secret level**. The test `test_external_or_is_refused_and_would_really_leak`
  actually performs this leak (with a private flag) and shows that the public API refuses it.

#### (b) Internal extension, attach (no update)
Turn an **existing** node into a new level: "I have a new file for exactly
`(doctor or nurse) and cardiology`, and that node is already in the tree." Only the new level's
header and file are appended.

#### (c) Internal extension, graft, broaden (no update)
Add a new branch under an existing gate **keeping its polynomial**: `t`-of-`n` becomes
`t`-of-`(n+1)`. The new child's share is `q(n+1)`. Nothing old changes, but **access is
broadened**: the new branch is one more way to satisfy the gate, and so everything above it.
Example: adding `pharmacist` under `(doctor or nurse)` lets pharmacists read the summary.

#### (d) Internal extension, graft, tighten (minor update)
"The report must now also require `hipaa_trained`." The gate becomes `(t+1)`-of-`(n+1)`.
* Re-share the gate with a **new polynomial with the same `q(0)`**. Everything above the gate is
  unchanged, because its secret is the same.
* Everything below the gate gets fresh shares: those leaves are recomputed, and levels *inside*
  the subtree get a new `C_i`, with their **same DEK re-wrapped**.
* **File bodies are never re-encrypted.** That is why we use KEM/DEM.
* **Edge case: you cannot take back what was already downloaded.** Someone who downloaded the old
  version keeps old access (true for all encryption). Revocation needs other techniques.

### 4.5 What the paper says, and where this code differs

The paper (Xiao et al. 2022, Section IV) was read in full and compared with this code. In one
sentence: **the hierarchy, the tree construction and the extension algorithms match; the
cryptographic equations are a different but equivalent instantiation.**

| Topic | Paper | This code | Plain-words reason |
|-------|-------|-----------|--------------------|
| Pairing | `e: G0×G0→GT` (both sides the same group) | Two different groups `G1`, `G2` (BLS12-381) | Modern, safer curve. It forces each piece into G1 or G2 so the pairing formulas still cancel. |
| User key | `D = g^α h^r`, `D_i = g^r·H1(i)^{r_i}`, `D'_i = h^{r_i}` | BSW07 form `D = g2^((α+r)/β)`, … | Both put a fresh random `r` in the key (anti-collusion). The baseline needs BSW07 keys, so using them for both keeps the benchmark fair. |
| Hiding the file key | A random group element `R̂`, stored as `C1 = R̂·e(g,g)^{ασ}` | The key is hashed straight from `e(g,g)^{ασ}` | Storing `R̂` needs saving a pairing-group element to disk; the library cannot. Hashing the value is the standard equivalent and gives smaller ciphertexts. |
| Proof | IND-CCA, random oracle model, CBDH assumption, needs an IND-CCA symmetric cipher | Not re-proved. AES-GCM tags catch every tampering we tried | Our KEM is not exactly the paper's, so its theorem does not directly apply. Do not claim it. |
| What the owner keeps | Only `σ` of each non-leaf node (encrypted, stored in the cloud) | Full polynomials and the file keys; `seal()` encrypts them for cloud storage | **Gap in the paper:** adding a branch under a gate (Case 1) needs the gate's whole polynomial, not just `σ`. |
| New root in external extension | Any threshold | AND only | Any other threshold leaks the old top level (see 4.3). |
| Tightening (Case 2) | Re-encrypts the **file data** of every affected node | Re-wraps only the 32-byte file key | Because of the key/data split, big files never need re-encryption. |
| Results | 10 files: ~23 s separate vs ~5 s hierarchical | 135 ms vs 30 ms (**4.5×**, same ratio) | Different language and curve, same behaviour. |

**Mini-lesson for explaining to others:** when you implement a paper, write down *every* place you
deviate and *why*. That table is what interviewers actually ask about.

---

## 5. Code walkthrough, file by file

```
src/ehcpabe/
├── pairing.py    → the math engine (G1, G2, GT, pairing, hashing)
├── sss.py        → polynomials + Lagrange (Section 2.6)
├── policy.py     → parse policy strings into trees + "who can decrypt what" planner
├── symmetric.py  → HKDF + AES-GCM
├── keys.py       → data classes + JSON serialisation
├── authority.py  → Setup, KeyGen
├── encrypt.py    → hierarchical Encrypt
├── decrypt.py    → Decrypt
├── extend.py     → the four extension operations + diff
└── errors.py     → PolicyError, AccessDenied, IntegrityError, ExtensionError
```

### `pairing.py`: the backend
* `PairingGroup` is an interface. The rest of the code calls `grp.g1_mul(P, k)` and never a
  library directly, so the library can be swapped.
* `ArkworksGroup` (default) wraps `py_arkworks_bls12381` (Rust, ~1 ms per pairing).
  `PyEccGroup` is the pure-Python fallback (~400× slower but runs anywhere). Choose with
  `EHCPABE_BACKEND=pyecc`.
* `gt_pow`: the Rust binding has no "GT to a power", so we implemented **fixed-window
  square-and-multiply**: precompute `a^0..a^15`, then process the exponent 4 bits at a time
  (4 squarings + 1 multiplication per 4 bits).
* `gt_inv(a) = a^(r−1)`: in a group of prime order `r`, `a^r = 1`, so `a^(r−1) = a⁻¹`.
* `multi_pair([P1,P2],[Q1,Q2])` computes `e(P1,Q1)·e(P2,Q2)` with one shared "final
  exponentiation", which is faster than two separate pairings.
* `g1_from_bytes` / `g2_from_bytes`: **subgroup-checked** decoding (§2.4).
* `ATTR_DST`: the domain-separation tag for hash-to-curve. Changing it changes every `H(attr)`, so
  old ciphertexts would stop decrypting.

### `sss.py`: secret sharing
* `random_poly(constant, degree, r)` → `[s, random, random, …]`
* `eval_poly(coeffs, x, r)`: Horner's rule `((a_d·x + a_{d−1})·x + …)`.
* `lagrange_coeffs(xs, z, r)`: the `L_i(z)` numbers from §2.6. `z = 0` recovers the secret, and
  `z = idx` is used for top-down derivation.
* `interpolate_coeffs(points, r)` / `poly_with_constraints(fixed, degree, r)`: build a polynomial
  through *chosen* points with the rest random. Extension needs this ("`q(1)` must be `s_old`,
  the rest random"; "`q(0)` must stay the same, with a higher degree").

### `policy.py`: language, tree, planner
* **Grammar** (recursive descent: one function per grammar rule):
  `expr` (ORs) → `and_expr` (ANDs) → `atom` (parentheses, `t of (...)`, `@label(...)`, or an
  attribute). Because `and_expr` sits *inside* `expr`, **AND binds tighter than OR**:
  `a or b and c` = `a or (b and c)`.
* `Node`: `id` (stable, unique: `n0, n1…`), `threshold`, `children`, `attr` (leaves only),
  `label` (transport nodes only).
* **Why stable ids?** Extensions add nodes, and old leaves must keep their names so we can prove
  "`leaf:n3` unchanged". The tree remembers `next_id`.
* `validate()` checks thresholds `1 ≤ t ≤ n`, unique labels, label syntax, at most 4096 nodes
  (a DoS guard), and that leaves have no children.
* `make_plan(tree, attrs)` is the **symbolic planner** (no crypto):
  1. `bottom_up`: mark nodes satisfied normally (`up`).
  2. `top_down`: a gate with ≥ t "points" (satisfied children, plus its own value if it was learned
     from its parent) is **determined** (`det`); its unsatisfied children become known
     (`from_top`).
  `accessible_levels()` = labels whose node is `up` or `from_top`.

### `authority.py`: Setup and KeyGen
* `setup()` returns `(PublicKey, MasterKey)`. `random_scalar()` returns **non-zero** values,
  because `β` must be invertible.
* `keygen()` normalises attribute names (lower case, strip, validate), then computes
  `D, D_j, D'_j` exactly as in §3.2. **One fresh `r` per call = per user** (anti-collusion).
* `hash_attr()` is memoised (`lru_cache`) because `H("cardiology")` is the same every time.

### `encrypt.py`: hierarchical Encrypt
* `share_subtree(...)`: the top-down sharing from §2.7, which stores every polynomial in `polys`
  (which becomes the owner state).
* `leaf_components(...)`: `C_y = g1^share`, `C'_y = H(attr)^share`.
* `level_header(...)`: `C_i = h^{s_i}`, `Z_i = Y^{s_i}`, `KEK = HKDF(Z_i, salt=ct_id,
  info=label|C_i)`, `W_i = AES-GCM(KEK, DEK)`.
* `make_level(...)`: fresh DEK, header, and `body = AES-GCM(DEK, file, aad=ct_id|label|name)`.
* `encrypt(pk, policy, files)` checks that **files ↔ labels match exactly**, then runs all of the
  above and returns `(Ciphertext, OwnerState)`.

### `decrypt.py`: Decrypt
* Plan first: unreachable requested levels → `AccessDenied` **before** any expensive pairing.
* `_Evaluator.value(node)` (memoised, so each leaf is paired **once** even when 10 levels use it):
  * leaf: `multi_pair([C_y, −D'_j], [D_j, C'_y])`
  * satisfied gate: interpolate the first `t` satisfied children at 0
  * `from_top` node: interpolate the parent's `_basis()` at this node's index
* Level key: `Z = e(C_i, D) · A⁻¹`, then KEK → unwrap DEK → decrypt body. Any GCM failure →
  `IntegrityError`.

### `extend.py`: the four operations
Every function **copies** its inputs and returns `(new_ct, new_state, report)`, so the old
version stays intact for `diff_ciphertexts(old, new)`, which compares every component
**byte-exactly** and reports `unchanged/changed/added/removed`.

### `keys.py`: data and JSON
* `PublicKey` stores `h` and `g1^α`, and derives `Y = e(g1^α, g2)` lazily. (The Rust binding
  can't load a GT element from bytes; DESIGN.md §6 explains why publishing `g1^α` is acceptable
  in the Type-3 setting.)
* `Ciphertext.size_breakdown()`: `abe_overhead` = leaf bytes + level headers, which is what we
  compare.
* `Ciphertext.from_dict()` re-checks every point **and** the structure (`check_consistency`):
  every leaf has components, and every label has a level pointing at the right node.

### `baseline/cpabe_bsw07.py`
Plain BSW07, one ciphertext per file, using the **same** backend and AEAD so the comparison is
fair. `level_policies()` cuts the integrated tree into stand-alone per-file policies.

---

## 6. Edge cases catalogue

| # | Situation | What happens | Where |
|---|-----------|--------------|-------|
| **Policy language** ||||
| 1 | Empty or whitespace-only policy | `PolicyError("empty policy")` | `_Parser.__init__` |
| 2 | Unbalanced parentheses `(a` / `a)` | `PolicyError` | `take(")")`, `parse()` |
| 3 | `a b` (missing operator) | `PolicyError("unexpected token")` | `parse()` |
| 4 | `4 of (a, b, c)` or `0 of (...)` | `PolicyError` (need 1 ≤ t ≤ n) | `atom()`, `validate()` |
| 5 | `Doctor` vs `doctor` | Same attribute (lower-cased) | `normalize_attr` |
| 6 | Attribute named `and`/`or`/`of` | `PolicyError` (reserved) | `normalize_attr`, `atom()` |
| 7 | Characters like `&`, `!`, spaces inside names | `PolicyError` | tokenizer |
| 8 | Same label twice `@x(a) and @x(b)` | `PolicyError("duplicate level label")` | `validate()` |
| 9 | Two labels on one node `@x(@y(a))` | `PolicyError` | `atom()` |
| 10 | Same attribute in two leaves `(a and b) or (a and c)` | Allowed: the key's `D_a` is used for both leaves | tree-based ABE handles this naturally |
| 11 | Huge policy (> 4096 nodes) | `PolicyError` (DoS guard) | `validate()` |
| 12 | `1 of (a,b)` / `2 of (a,b)` | Printed as `a or b` / `a and b` | `to_string()` |
| **Keys** ||||
| 13 | User with **no** attributes | Key has only `D`; every decrypt → `AccessDenied` | `test_hospital_levels` |
| 14 | Duplicate attributes in the key request | Set semantics, so they are deduplicated | `keygen` |
| 15 | Key from **another authority** | Policy "satisfied" but `IntegrityError` | `test_key_from_another_authority` |
| 16 | Frankenstein key (pieces from several users) | `IntegrityError` | collusion tests |
| **Encrypt** ||||
| 17 | Policy without any `@label` | `PolicyError` (nothing to encrypt) | `encrypt` |
| 18 | Files dict missing a label, or with an extra one | `PolicyError` listing both | `encrypt` |
| 19 | Empty file `b""` | Works (GCM encrypts 0 bytes plus a tag) | `test_single_leaf_policy_and_empty_file` |
| 20 | 1 MiB file | Works; ABE cost unchanged (only AES grows) | `test_named_files_and_large_body` |
| 21 | Policy is a single attribute, `@only(admin)` | Root is a leaf; works | same test |
| 22 | Same files encrypted twice | Different ciphertexts (randomised) | IND-CPA intuition test |
| **Decrypt** ||||
| 23 | Ask for a level you can't reach | `AccessDenied` *before* any pairing | `decrypt` |
| 24 | Ask for a level that doesn't exist | `KeyError` | `decrypt` |
| 25 | Reach a level only via a higher one (top-down) | Decrypts | `test_downward_derivation…` |
| 26 | Several ways to satisfy a gate | Uses the first `t` satisfied children (deterministic) | `_Evaluator.value` |
| **Tampering / malformed input** ||||
| 27 | One bit flipped in body / nonce / wrapped DEK | `IntegrityError` | `test_tampering_is_detected` |
| 28 | Leaf point replaced with another valid point | `IntegrityError` (wrong share) | same |
| 29 | Tree edited (attribute renamed, threshold lowered) | `IntegrityError` | same |
| 30 | File name changed | `IntegrityError` (it is in the AAD) | same |
| 31 | Level copied from another ciphertext | `IntegrityError` (ct_id in KDF salt and AAD) | `test_level_swap…` |
| 32 | Two levels swapped/renamed | `IntegrityError` (label in KDF info and AAD) | `test_level_rename…` |
| 33 | Whole ciphertext re-randomised (`s → s+t`) | `IntegrityError` | `test_homomorphic…` |
| 34 | Garbage bytes or off-subgroup point | `ValueError` on load | `test_invalid_point…` |
| 35 | Leaf or level deleted from JSON | `IntegrityError` on load | `test_structural_mismatch…` |
| **Extension** ||||
| 36 | External extension with OR | Impossible via the API (always AND); the leak is demonstrated | `test_external_or…` |
| 37 | Attach to a node that is already a level | `ExtensionError` | `test_internal_attach_errors` |
| 38 | Attach/graft to a non-existent node id | `ExtensionError` | same |
| 39 | New label equal to an existing one | `ExtensionError` | same |
| 40 | Graft under a **leaf** | `ExtensionError` ("graft under its parent") | `test_graft_errors` |
| 41 | `label` without `data` (or the reverse) | `ExtensionError` | same |
| 42 | `@labels` inside the added sub-policy | `ExtensionError` (use `label=`) | same |
| 43 | Owner state from a different ciphertext | `ExtensionError` | `test_state_mismatch…` |
| 44 | Extension applied repeatedly | Works; ids stay unique | `test_external_extension_can_be_repeated` |
| 45 | Tighten, then extend again | Works (the state is updated) | `test_graft_tighten…` |
| 46 | Users who downloaded before tightening | Keep old access (cannot be revoked) | documented |
| 47 | A level under a non-AND gate, e.g. `@top(@a(x) or y)` | `PolicyError`/`ExtensionError` (a user with only `y` could read `@a`), unless `allow_derived_access=True` | `derived_access_risks`, `test_derived_access_is_refused_by_default` |
| 48 | Attach a new level to a node that sits under an OR gate (e.g. the `nurse` leaf) | `ExtensionError` for the same reason | `test_graft_that_creates_derived_access_is_refused_by_default` |
| 49 | Owner state stored in the cloud | Use `state.seal(key)`; wrong key, wrong ciphertext id or a changed byte → `IntegrityError` | `test_sealed_owner_state_roundtrip_and_tamper` |

---

## 7. The tests, and what each one proves

Run: `make test` (87 fast tests) or `make test-all` (88, including the pure-Python backend).

* **`test_correctness.py` (51)**
  * Parser round-trips and 16 malformed policies → the language is well-defined.
  * Shamir/Lagrange → the core maths is right.
  * `test_hospital_levels` (10 attribute sets) → the exact access matrix of §1.
  * `test_random_policies_match_symbolic_oracle` → **100 random (policy, attributes) pairs**: the
    cryptography decrypts *exactly* what the planner predicts, no more and no less. This one test
    gives strong evidence of correctness for arbitrary trees.
  * JSON round-trips, and **baseline equivalence** (EH-CP-ABE and BSW07 give the same access for
    nested policies).
* **`test_extend.py` (14)**: byte-exact "nothing old changed", AND-only safety plus the actual
  leak, broaden vs tighten semantics, refusal of derived access, sealed owner state, error cases.
* **`test_security.py` (23)**: unauthorised users, collusion of 2–3 users, foreign authority,
  10 tampering vectors, level swap/rename, the malleability attack, invalid points, and the
  `pyecc` backend.

**How to write a new test:** use the `keys` fixture (one authority per session) or `hospital`
(a ready-made 3-level ciphertext) from `tests/conftest.py`.

---

## 8. Reading the benchmarks

* **Encrypt vs levels**: EH-CP-ABE grows slowly (one leaf and one header per new level); BSW07
  grows **quadratically** (every file repeats the whole lower policy). 10 levels: **4.5×**.
* **Decrypt vs levels**: an even bigger gap (**5.4×**), because our decryptor pairs every shared
  leaf **once** (memoisation) while BSW07 pairs it once per file.
* **Size**: 19 leaves vs 145 leaves → **82.6% smaller**.
* **k = 1**: both are equal. EH-CP-ABE with one level *is* BSW07, which is a sanity check.
* **Extension**: external extension costs a **constant ~2.5 ms**, whatever the size. Tightening
  the **top** gate is the worst case (its subtree is everything), so it costs about as much as
  re-encrypting, but it **still never re-encrypts file bodies**, which matters for big files.
* Error bars are the standard deviation over 5 runs. Absolute numbers depend on the CPU; the
  **ratios** are the result to quote.

---

## 9. How to explain this to others

### 30-second version (elevator / HR)
"I built a system where files in the cloud are encrypted so that the **access rule is part of
the encryption**. A nurse's key opens the summary, a cardiologist's key opens the report too,
and nobody, not even the cloud provider, can bypass it. I implemented a 2022 IEEE paper that
packs a whole hierarchy of files into one ciphertext and lets you add new files later without
re-encrypting. It is 4.5× faster and 83% smaller than encrypting each file separately."

### 2-minute version (technical interviewer)
1. **Problem**: role/attribute-based access in an untrusted cloud.
2. **CP-ABE**: the policy goes into the ciphertext and attributes into user keys. Decryption works
   iff the attributes satisfy the policy, enforced by **bilinear pairings** and **Shamir secret
   sharing in the exponent**.
3. **Collusion resistance**: each user's key is randomised with their own `r`, so keys can't be
   combined.
4. **Hierarchy**: one integrated tree with labelled "transport nodes"; leaf components are shared
   by all files → 4.5× faster, 83% smaller with 10 levels.
5. **Extension**: new levels can be attached above (AND only, because OR would leak, and I
   demonstrate the leak in a test) or inside the tree; tightening re-randomises only the affected
   subtree and re-wraps 32-byte keys, never file bodies.
6. **Engineering**: BLS12-381 via Rust bindings, KEM/DEM with HKDF and AES-GCM, 88 tests
   including tampering and a homomorphic re-randomisation attack.

### 10-minute whiteboard script
1. Draw the hospital table (§1) and ask: "how do you give each person the right access when the
   server is untrusted?"
2. Draw the tree (§4.1). Explain leaves = attributes, gates = thresholds.
3. Explain Shamir with the mod 11 example (§2.6): "a gate is a polynomial; children hold points".
4. Write `e(g^a, g^b) = e(g,g)^(ab)` and say: "this is the one multiplication we need".
5. Write the decryption cancellation from §3.2 step by step (leaf, then root).
6. Collusion (§3.3): "different users' paint colours never match".
7. Hierarchy: "same leaves, many locks, one per transport node".
8. Extension: draw the new `AND(old_root, board_member)` root, and show why OR leaks.
9. Show the result plots.

### Analogies that work
* **ABE** is like a lock that only opens for a key carrying the right *badges*, where the
  lock's rule is printed inside the box and nobody at the post office can change it.
* **Secret sharing** is a treasure map torn into pieces: any 2 of 3 pieces show the treasure, and
  1 piece shows nothing.
* **Collusion resistance**: each employee's badges are welded to their own frame; you can't move
  a badge to someone else's frame.
* **Hierarchical encryption**: a building with nested rooms. The lobby, the ward and the records
  room share the same doors on the way in, so you don't build three separate buildings.

### Interview questions with model answers

**Q1. CP-ABE vs KP-ABE?** In CP-ABE the policy is in the ciphertext and attributes in the key,
so the **data owner** controls access, which suits cloud sharing. In KP-ABE the policy is in the
key and attributes label the data, so the **key issuer** controls access (audit logs,
subscriptions).

**Q2. How does ABE prevent collusion?** Every key is randomised with a per-user secret `r` that
appears in `D` and in every `D_j`. Decryption needs `e(g,g)^(r·s)` with one consistent `r`.
Mixing users' components gives inconsistent `r`'s that never cancel.

**Q3. What does "hierarchical" add?** Files with nested policies are encrypted under one
integrated tree. Shared policy parts (leaf components) are computed and stored once. A user
satisfying a higher level automatically gets the lower ones. The cost grows linearly instead of
quadratically.

**Q4. What is a bilinear pairing, and why does ABE need it?** A map `e: G1×G2→GT` with
`e(g^a, h^b) = e(g,h)^(ab)`. ABE has to combine the ciphertext's secret `s` with the key's
secrets (`α`, `r`), which means multiplying two hidden exponents. Without the pairing, group
operations can only add exponents.

**Q5. What does IND-CCA in the random oracle model mean?** The attacker can't distinguish which
of two messages was encrypted, even when allowed to request decryptions of other ciphertexts.
"Random oracle model" means the proof treats the hash functions as perfectly random. In my
implementation, CCA-style protection comes from KDF-bound AES-GCM, and I test 10+ tampering
attacks including a homomorphic re-randomisation; the paper has the formal proof.

**Q6. How would you handle revocation?** ABE's known weakness. Options: (1) time-bound attribute
keys (`valid_2026_q1`) and regular re-keying; (2) proxy re-encryption in the cloud;
(3) re-encrypting affected ciphertexts. With KEM/DEM only the DEK needs re-wrapping, which is
cheap; (4) revocation-list schemes. All of them trade complexity against how quickly access ends.

**Q7. How is this similar to RBAC/ABAC in an IAM product?** Same concepts (attributes, policies,
roles = attribute bundles). The difference is **enforcement**: IAM/ABAC relies on a trusted
server (a policy decision point) to check and release data; CP-ABE enforces the policy
**mathematically**, so it holds even if storage is compromised. In practice they are combined:
IAM decides which attributes you get (KeyGen = the identity provider), and ABE protects data at
rest.

**Q8. Why AES-GCM instead of encrypting the file with ABE directly?** ABE encrypts a group element
(one number), it is slow, and the ciphertext would grow. Hybrid encryption is standard: ABE
protects a 32-byte key, AES encrypts gigabytes. GCM also adds integrity.

**Q9. Why does external extension have to be AND?** With an OR, the new root's polynomial is a
constant equal to the old root's secret, so anyone satisfying the *new* branch alone would
decrypt the old top level. My test demonstrates that leak.

**Q10. Why BLS12-381 instead of the curves in the paper?** Modern ~128-bit security, fast Rust
implementation, standard hash-to-curve. It is Type-3, so I adapted the formulas to put each
component in G1 or G2 such that every pairing still cancels.

---

## 10. Glossary

| Term | Meaning |
|------|---------|
| **AA** | Attribute Authority: the trusted party that runs Setup and issues keys |
| **AAD** | Associated data that AEAD authenticates but does not encrypt |
| **AEAD** | Authenticated encryption (confidentiality + integrity), e.g. AES-GCM |
| **AES** | The standard symmetric block cipher; we use 256-bit keys |
| **ABAC / RBAC** | Attribute-/Role-Based Access Control (server-enforced, as in IAM products) |
| **Access tree** | A policy drawn as a tree of threshold gates with attribute leaves |
| **Attribute** | A property in a user's key (`doctor`, `dept:cardiology`) |
| **BDH** | Bilinear Diffie–Hellman assumption: `e(g,g)^(abc)` is hard from `g^a, g^b, g^c` |
| **Bilinear** | `e(g^a, h^b) = e(g,h)^(ab)` |
| **BLS12-381** | The pairing-friendly elliptic curve used here (~128-bit security) |
| **BSW07** | Bethencourt–Sahai–Waters 2007, the first practical CP-ABE (our baseline) |
| **Ciphertext (CT)** | The encrypted output; here, the tree, leaves, level headers and bodies |
| **Collusion** | Users combining keys to get more access than any of them has |
| **CP-ABE / KP-ABE** | Ciphertext-Policy / Key-Policy ABE |
| **CPA / CCA** | Chosen-Plaintext / Chosen-Ciphertext Attack security notions |
| **DEK / KEK** | Data-Encryption Key / Key-Encryption Key |
| **Discrete log** | Finding `x` from `g^x`; infeasible in our groups |
| **Domain separation** | Labelling hash inputs so different uses never collide |
| **EH-CP-ABE** | Extendable Hierarchical CP-ABE (Xiao et al. 2022), this project |
| **External extension** | Adding a new level *above* the existing tree (no update) |
| **FH-CP-ABE** | File Hierarchy CP-ABE (Wang et al. 2016), the predecessor |
| **G1, G2, GT** | Source and target groups of the pairing |
| **Gate** | An internal tree node: "t of n children" |
| **Generator** | The element whose powers produce the whole group |
| **GCM tag** | The 16-byte authenticator; a mismatch means tampering |
| **Hash-to-curve** | Hashing a string to a curve point (RFC 9380) |
| **HKDF** | HMAC-based Key Derivation Function (RFC 5869) |
| **Hybrid encryption** | Public-key crypto for a key + symmetric crypto for the data (KEM/DEM) |
| **IND-CPA / IND-CCA** | Indistinguishability-based security definitions |
| **Internal extension** | Adding or changing a level *inside* the tree (attach / graft) |
| **Lagrange interpolation** | Recovering a polynomial's value from enough points |
| **Leaf component** | `(C_y, C'_y)`: ciphertext parts for one attribute leaf |
| **LSSS** | Linear Secret Sharing Scheme (matrix form of policies) |
| **Malleable** | A ciphertext can be changed into a related valid one |
| **Master key (MSK)** | The authority's secret `(α, β)`; it can make any key |
| **Monotone** | More attributes never reduce access |
| **Nonce** | A number used once (the GCM IV) |
| **Order (r)** | The number of elements in the group (a 255-bit prime) |
| **Owner state** | The owner's private polynomials and DEKs, needed to extend later |
| **Pairing** | The bilinear map `e` |
| **Policy** | The rule deciding who can decrypt (`doctor and cardiology`) |
| **Public key (PK)** | `(h = g1^β, g1^α)`: anyone can encrypt with it |
| **Random oracle** | An idealised perfect hash used in proofs |
| **Revocation** | Removing a user's access; hard in ABE |
| **Scalar** | A number mod `r` used as an exponent |
| **Secret key (SK)** | A user's key: `D` and `(D_j, D'_j)` per attribute |
| **Shamir secret sharing** | Splitting a secret with a polynomial so that t shares recover it |
| **Share** | `q(i)`: one point of the polynomial given to child `i` |
| **Subgroup check** | Verifying a point lies in the prime-order group |
| **Threshold** | `t` in "t of n" |
| **Transport node** | A tree node where one file's (level's) policy is complete, written `@label` |
| **Type-3 pairing** | `G1 ≠ G2` with no efficient map between them |
| **Wrap** | Encrypt a key with another key |
| **Zr / Zr\*** | Integers mod r / without zero |

---

## 11. Self-check exercises

1. With `q(x) = 4 + 5x (mod 13)`, compute the shares for children 1 and 2, then recover `q(0)`
   with Lagrange. *(Answer: q(1)=9, q(2)=14 mod 13=1; L1(0)=2, L2(0)=−1 → 2·9 − 1 = 17 = 4 ✔)*
2. Show by hand that `e(C_y, D_j)·e(−D'_j, C'_y) = e(g1,g2)^(r q)`. Which term cancels, and why
   does that need the *same* `r_j` in `D_j` and `D'_j`?
3. For `@top(@low(x) or z)`, which levels can a `{z}` user read? Why? *(Answer: both; OR shares
   the same secret to every child.)*
4. How many leaf components do EH-CP-ABE and BSW07 store for the hospital policy?
   *(Answer: 4 vs 2+3+4 = 9.)*
5. Why does `extend_external` refuse OR? Write the polynomial for `OR(old, x)`.
6. After tightening the report gate, which ciphertext components change? Check your answer with
   `make demo`, step 8.
7. Run `EHCPABE_BACKEND=pyecc make test-all` and compare the speed. Why is it slower?
8. Change one character of `ATTR_DST` in `pairing.py` and run the tests with an *old* saved
   ciphertext. What happens, and why?
