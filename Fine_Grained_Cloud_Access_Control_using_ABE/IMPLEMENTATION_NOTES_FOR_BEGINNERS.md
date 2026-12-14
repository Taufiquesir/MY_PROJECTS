# Implementation Notes for Beginners
### Fine-Grained Cloud Access Control with Attribute-Based Encryption (EH-CP-ABE)

You do **not** need to know cryptography to read this. Every new word is explained when it first appears. After reading, you should be able to explain every part of the project to another person.

**How to read this file**

- Parts 1 to 4: the ideas (read in order).
- Part 5: where each idea lives in the code.
- Part 6: edge cases (the strange situations).
- Parts 7 to 9: tests, speed results, and how to explain the project.
- Part 10: a word list. Come back to it any time.
- Part 11: small exercises.

## Contents

1. The problem
2. The basic ideas (encryption, hashes, maths, curves, pairings, secret sharing, trees)
3. Attribute-Based Encryption (CP-ABE and BSW07)
4. Hierarchy and extension (the paper's ideas), and 4.5: paper vs this code
5. Code walk-through
6. Edge cases
7. The tests
8. The speed results
9. How to explain this to others (with interview answers)
10. Word list
11. Exercises

---

## 1. The problem

A hospital keeps patient records in the **cloud** (computers owned by another company). Each patient has 3 files:

| Level | File | Who should read it |
|---|---|---|
| Low | discharge **summary** | any doctor or nurse |
| Middle | diagnosis **report** | doctors or nurses **in cardiology** |
| High | **full record** | **senior** cardiology doctors or nurses |

**Problem 1: we do not trust the cloud.** Cloud workers, hackers, or a stolen backup must not see the data. So we must **encrypt** (lock) the data **before** we upload it.

**Problem 2: who gets the key?** With normal locking, one key opens one file. If everyone shares one key, a nurse can read the full record. If we make a separate copy for each person, we get thousands of copies. And every new employee means we lock everything again.

**The answer: Attribute-Based Encryption (ABE).**

- We lock a file with a **rule** (called a *policy*), for example `(doctor or nurse) and cardiology`.
- Each person gets a key that lists their **attributes** (facts about them), for example `{nurse, cardiology}`.
- The key opens the file **only if the attributes match the rule.**
- The check is done **by the maths**. No server decides. So even a bad cloud cannot cheat.

**Problem 3: waste.** The 3 files have rules inside rules. The "report" rule contains the "summary" rule. The "full" rule contains the "report" rule. Normal ABE locks each file separately, so it repeats the shared parts 3 times. **Hierarchical ABE** locks all 3 files in **one** package and shares the common parts.

**Problem 4: rules change.** Next month the hospital adds an audit log. Or it decides the report also needs `hipaa_trained`. Locking everything again is slow. The paper we build (**EH-CP-ABE**, 2022) lets you **add or change levels later** without locking the old data again, or with only a small update.

> **One sentence:** Lock many linked files once, so each user opens exactly the levels their attributes allow, and add new levels later without locking again.

---

## 2. The basic ideas

### 2.1 Locking data (encryption)

- **Plaintext:** the readable data.
- **Ciphertext:** the locked data. It is safe to store anywhere.
- **Key:** the secret that unlocks the data.
- **Symmetric encryption:** the same key locks and unlocks. Example: **AES**. It is very fast. We use it for the files.
- **Public-key encryption:** one public key locks, a different private key unlocks. ABE is a special kind of this.
- **Hybrid encryption (KEM and DEM):** public-key maths is slow and works only on small values. So we use it only to protect a small random key. That small key locks the big file.
  - **KEM** = the part that makes and protects the key (here: the ABE part).
  - **DEM** = the part that locks the data with that key (here: AES-GCM).
- **DEK** (Data Encryption Key): the small random key that locks one file.
- **KEK** (Key Encryption Key): a key whose only job is to lock another key. Locking a key with another key is called **wrapping**.

**AES-GCM.** GCM is a way to use AES. It gives *AEAD* (authenticated encryption):

- It adds a 16-byte **tag** (a check value). If anyone changes even **one bit** of the data, the tag fails and opening is refused. This is how we catch tampering.
- It can also protect extra plain text, called **AAD** (associated data). We put the package id, the level name, and the file name there. If someone changes them, the tag fails.
- It uses a **nonce** (a 12-byte number used once). **Edge case:** if you use the same nonce twice with the same key, GCM is broken. We avoid this: every key is new and random, and every nonce is random.

### 2.2 Hashes and key makers

- **Hash function** (SHA-256): turns any input into a short fixed "fingerprint". You cannot reverse it.
- **KDF** (key derivation function): turns secret material into a clean key. We use **HKDF**. Why? The ABE maths gives a large structured value (576 bytes). That is the wrong size and shape for an AES key. So we hash it into a clean 32-byte key.
  - `salt` = extra context (we use the package id).
  - `info` = a label so the same secret gives different keys in different places. This is called **domain separation**.
- **Hash-to-curve:** a hash whose output is a **point on a curve**. We use it to turn the word `cardiology` into a point.
- **Random oracle model (ROM):** a way to write proofs. We pretend the hash is a perfect random function. Real hashes are not perfect, but this is a common and accepted way to prove things.

### 2.3 Clock maths and groups

- **mod:** the remainder after division. `17 mod 5 = 2`. Think of a clock: 10 o'clock plus 5 hours is 3 o'clock.
- **Prime number:** divisible only by 1 and itself. If you work "mod a prime", every non-zero number has an **inverse** (a number that multiplies with it to give 1). Example mod 11: `2 x 6 = 12 = 1`, so the inverse of 2 is 6. This is how we "divide".
- **Zr:** the numbers `0, 1, ..., r-1`, with + and x done mod `r`. Our `r` is a 255-bit prime. All our secret numbers live here.
- **Group:** a set with one operation. In ABE we use groups where one point `g` (the *generator*) makes every other element by repeating the operation: `g, g^2, g^3, ...`.
- **Discrete log problem:** given `g` and `g^x`, find `x`. This is **very hard** in our groups. Going forward is easy. Going back is not. All our safety comes from this.
- **Notation warning.** Papers write `g^x`. Curve code writes `x * P`. They mean the **same thing**. In our code `grp.g1_mul(P, k)` means "P to the power k".

### 2.4 Elliptic curves

An **elliptic curve** is a set of points `(x, y)` that fit an equation. You can "add" two points. Adding a point to itself `k` times is written `k * P`. It is fast to do and very hard to undo.

- **BLS12-381** is the curve we use. It gives about **128-bit security**. It is also used in Ethereum 2 and Zcash.
- It has **three** groups: **G1** (points of 48 bytes), **G2** (points of 96 bytes), and **GT** (values of 576 bytes). All three have the same size `r`.
- **Compressed point:** we save `x` and one extra bit instead of `x` and `y`. This halves the size.
- **Invalid-point attack:** the curve has more points than our safe group. If an attacker gives us a point from outside the safe group, our maths can leak secrets. **Edge case handled:** whenever we load a point we check that it is on the curve **and** in the safe group. If not, we raise `ValueError` (`pairing.py`, `g1_from_bytes`). Test: `test_invalid_point_encodings_are_rejected`.

### 2.5 Pairings (the key tool)

A **pairing** is a function `e` that takes one point from G1 and one from G2, and gives a value in GT. It has one special rule, called **bilinearity**:

```
e(g1^a, g2^b) = e(g1, g2)^(a*b)
```

You can move the numbers `a` and `b` out of the points, and they **multiply**.

**Easy picture.** Think of each point as just its exponent: `g1^a` is "a", `g2^b` is "b". Inside G1 or G2 you can only **add** exponents. The pairing gives you **one multiplication**. ABE needs exactly one multiplication, to mix the secret of the package with the secret of the key.

**Why does ABE need it?** Decrypting must produce `e(g,g)^(alpha*s)`. It depends on a secret from the **package** (`s`) and a secret from the **key** (`alpha`). Without a pairing you cannot multiply two hidden numbers.

**Pairing types:**

- **Type 1:** G1 and G2 are the same group. Old curves. Slow or weak today.
- **Type 3:** G1 and G2 are different, with no easy link between them. BLS12-381 is Type 3. **What this means for code:** every pairing must take one G1 point and one G2 point. So we must decide which group each piece lives in, so the formulas still cancel. In this project: package pieces `C_y` in G1 and `C'_y` in G2. Key pieces `D` and `D_j` in G2 and `D'_j` in G1.

**CBDH assumption** (*computational bilinear Diffie-Hellman*): given `g, g^a, g^b, g^c`, it is hard to compute `e(g,g)^(abc)`. With a pairing you can get `e(g,g)^(ab)`. But the third number is out of reach. The paper's proof says: "if you could break our scheme, you could solve this hard problem."

### 2.6 Secret sharing (the heart of ABE)

**Shamir secret sharing.** Share a secret `S` among `n` people so that any `t` of them can get it back, but `t-1` people learn **nothing**.

1. Pick a random polynomial of degree `t-1` where `q(0) = S`. For `t = 2` this is a line: `q(x) = S + a*x`.
2. Give person `i` the **share** `q(i)`.
3. Any `t` points fix the polynomial (2 points make a line, 3 points make a parabola). So `t` people can rebuild it and read `q(0)`. With fewer points, every possible secret still fits, so they learn nothing.

**Example (mod 11, t = 2).** Secret `S = 7`, random `a = 3`. So `q(x) = 7 + 3x`.
Shares: `q(1) = 10`, `q(2) = 13 mod 11 = 2`, `q(3) = 16 mod 11 = 5`.

**Lagrange interpolation** gets the secret back from shares `(1, 10)` and `(3, 5)`:

```
L1(0) = (0 - 3) / (1 - 3) = (-3) / (-2) = 3 * 6 = 18 = 7   (mod 11)
L3(0) = (0 - 1) / (3 - 1) = (-1) / 2   = -6 = 5            (mod 11)
q(0)  = 10*7 + 5*5 = 95 = 7   (mod 11)     <- the secret
```

**"In the exponent".** In ABE the user never sees the shares. The user only sees `X^share` for some value `X`. That is fine, because the joining is linear:

```
(X^10)^7 * (X^5)^5 = X^(70+25) = X^95 = X^7     <- the secret, still hidden in the exponent
```

This is the function `_interpolate()` in `decrypt.py`.

**Edge cases:** the x-values must all be **different** (if two are equal, there is a division by zero, and `lagrange_coeffs` raises `ValueError`). And **0 is never a child number**, because 0 is where the secret lives. Children are numbered 1, 2, 3, ...

### 2.7 Rules and trees

- **Attribute:** a fact about a user (`doctor`, `cardiology`, `clearance=3`).
- **Policy (rule):** a condition on attributes.
- **Access tree:** the rule drawn as a tree.
  - **Leaves** are attributes.
  - **Inner nodes (gates)** say "`t` of `n` children must be true". **AND** means `n` of `n`. **OR** means `1` of `n`. You can also have `2 of (a, b, c)`.
- A leaf is **satisfied** if the user has the attribute. A gate is satisfied if at least `t` children are.
- **Monotone:** more attributes never hurt. ABE only supports such rules, so "not intern" is impossible directly. A workaround is to give a `non_intern` attribute.
- **LSSS** is a matrix way to write the same rules. We use trees, like the paper.

**How a tree shares a secret (top to bottom).** The root gets the secret `s` as `q_root(0)`. Every gate with threshold `t` gets a polynomial of degree `t-1`. **Child number `i` gets `q_parent(i)` as its own secret** and shares it further down. If you satisfy the tree, you climb back up using Lagrange, one gate at a time, until you have `s`.

---

## 3. Attribute-Based Encryption (CP-ABE and BSW07)

### 3.1 History

| Year | Scheme | Idea |
|---|---|---|
| 2001 | IBE (Boneh and Franklin) | your name or email **is** your public key |
| 2005 | Fuzzy IBE (Sahai and Waters) | open if your identity is "close enough". ABE starts here |
| 2006 | KP-ABE | the **rule is in the KEY**, attributes are on the data |
| 2007 | **CP-ABE (BSW07)** | the **rule is in the DATA**, attributes are in the key |
| 2016 | FH-CP-ABE | many linked files in one package |
| 2022 | **EH-CP-ABE** | linked files **and** extendable rules |

**KP-ABE vs CP-ABE** (a common interview question):

| | KP-ABE | CP-ABE |
|---|---|---|
| Data is labelled with | attributes | a **rule** |
| Key is labelled with | a **rule** | attributes |
| Who decides access | the **key issuer** | the **data owner** |
| Good for | logs, pay TV | **cloud sharing** (the owner decides) |

### 3.2 The four steps (as in our code)

**Setup** (authority, once): pick random `alpha` and `beta`.
```
PK  = ( h = g1^beta , g1^alpha )     (Y = e(g1,g2)^alpha is computed from it)
MSK = ( alpha , beta )               (kept secret)
```

**KeyGen** (authority, for each user with attributes S): pick a random `r` **for this user**.
```
D    = g2^((alpha + r) / beta)
for each attribute j:  pick a random r_j
D_j  = g2^r * H(j)^(r_j)
D'_j = g1^(r_j)
```

**Encrypt** (owner): pick a random secret `s` and share it down the tree.
```
for every leaf y with share q_y(0):
      C_y  = g1^(q_y(0))        C'_y = H(attribute of y)^(q_y(0))
C   = h^s = g1^(beta * s)
file key = HKDF( Y^s ) = HKDF( e(g1,g2)^(alpha*s) )
```

**Decrypt** (user):

1. **At each leaf** whose attribute the user has:
   ```
   e(C_y, D_j) * e(-D'_j, C'_y)
     = e(g1^q, g2^r * H^(r_j)) * e(g1^(-r_j), H^q)
     = e(g1,g2)^(r*q) * e(g1,H)^(q*r_j) * e(g1,H)^(-r_j*q)
     = e(g1,g2)^(r*q)          <- the H parts cancel!
   ```
2. **Climb the tree** with Lagrange in the exponent. At the root you get `A = e(g1,g2)^(r*s)`.
3. **Remove the blinding:**
   ```
   e(C, D) = e(g1^(beta*s), g2^((alpha+r)/beta)) = e(g1,g2)^(s*(alpha+r))
           = e(g1,g2)^(alpha*s) * e(g1,g2)^(r*s)
   e(C, D) / A = e(g1,g2)^(alpha*s)        <- the source of the file key
   ```
   `beta` cancels (`beta * 1/beta`). The user's `r` cancels (divided out by `A`).

### 3.3 Why users cannot join keys (very important)

Alice has `{doctor}`. Bob has `{cardiology}`. The rule is `doctor AND cardiology`. Neither can open it alone. **Can they join their keys?** No.

- Alice's leaf gives `e(g,g)^(r_A * q1)`. Bob's leaf gives `e(g,g)^(r_B * q2)`.
- Joining them gives `e(g,g)^(r_A*q1*L1 + r_B*q2*L2)`. This is **not** `e(g,g)^(r*s)` for any single `r`. The two values are blinded by different random numbers.
- To remove the blinding you need `e(g,g)^(r_A * s)` with Alice's `r_A` everywhere. The mixed value does not fit. So you get a wrong key, and **AES-GCM refuses it** (`IntegrityError`).

**Picture:** every key is "painted" with its owner's secret colour `r`. To open the box, all the paint you use must be the **same colour**. Pieces from two people never match.

Test: `test_collusion_two_users_mix_components` tries the key `D` of all three users with joined pieces.

### 3.4 Security words

- **IND-CPA:** an attacker picks two messages and gets one locked. They cannot tell which one. So the lock must be **random**: the same file locked twice gives different results. Test: `test_ciphertext_contains_no_plaintext_and_is_randomised`.
- **IND-CCA:** the same game, but the attacker may also ask for the opening of **other** locked packages. This is stronger. It stops "change the package and see what happens" attacks. A scheme is **malleable** if you can turn one valid package into another related valid one. Plain BSW07 is malleable (CPA only).
- **What this code does:** the pairing part is BSW07 (CPA). On top of it, every key is made by HKDF **tied to the package id, the level, and `C_i`**, and everything is checked by AES-GCM. So every change we tried is rejected. This includes a clever **re-randomising attack** (turning a lock for `s` into a lock for `s + t`). Test: `test_homomorphic_rerandomisation_attack_is_caught`.
- **The paper's proof** (IND-CCA, random oracle model, CBDH assumption, Theorem 1) is **not re-proved here.** Our key step is slightly different from the paper's (see 4.5), so the proof is not claimed for this code. Say this honestly in interviews.

---

## 4. Hierarchy and extension

### 4.1 One tree, many files (transport nodes)

Instead of three trees, draw **one** tree. Mark the node where each file's rule is complete. A marked node is a **transport node**. In our rule language it is written `@name( ... )`:

```
@full( @report( @summary(doctor or nurse) and cardiology ) and senior )

                 @full  AND
                 +--------+-----------+
           @report AND              senior
           +------+-------+
     @summary OR          cardiology
       +---+---+
    doctor   nurse
```

- The secret is split down the tree **once**. Each node `x` has its own secret `q_x(0)`. Level `i` uses the secret of its transport node: `s_i = q_(transport node i)(0)`.
- **The lock pieces for attributes are made once and shared by all levels.** Here: 4 leaves instead of 2 + 3 + 4 = 9 if we locked the files separately. **This is the whole saving.**
- For each level we add only: `C_i = h^(s_i)`, a wrapped `DEK`, and the locked file.

### 4.2 Opening a level, and a hidden edge case

To open level `i` you need `e(g,g)^(r*s_i)` at its transport node. There are two ways to get it:

1. **From below:** you satisfy the rule under that node. This is the normal way. It is the only way the paper's Decrypt uses.
2. **From above:** if you satisfy a **parent gate**, you know enough points of its polynomial to know the **whole polynomial**. Then you can compute it at any child number, even for children you did **not** satisfy.

The maths allows way 2. So our code computes it too. It means "whoever opens a higher level also opens the levels under it". Our checker `accessible_levels()` predicts the result. A test compares the maths with the predictor 100 times.

**The edge case.** In a gate that is **not AND**, way 2 gives access to people outside the level's own rule:
```
@top( 2 of ( @low(x and y), a, b ) )
```
A user with `{a, b}` satisfies `top` (2 of 3). So they know the polynomial and get `low` **without having `x` and `y`**. Another example: `@top(@a(x) or y)`. A user with only `y` can read `@a`. In an OR gate every child has the same secret as the parent.

**This is now checked for you.** `derived_access_risks(tree)` lists every level that has a non-AND gate above it. AND gates are safe, because meeting an AND gate means meeting all its children. `encrypt()` and the extension functions **raise an error** for such trees. If you really want the wider access, pass `allow_derived_access=True`.
Simple rule: build hierarchies as `higher = AND(lower, something extra)`.
Tests: `test_derived_access_is_refused_by_default`, `test_downward_derivation_through_threshold_gate`.

### 4.3 Extension: adding data later

After locking, the owner keeps a private note, the **owner state** (`OwnerState`). It holds the polynomial of every node and the `DEK` of every level. **Treat it like a master key for that package. Never upload it unlocked.** (You can lock it with `seal(key)` and store it in the cloud.)

**(a) External extension: a new, stricter level above everything**
```
new root = AND( old root , extra rule )      marked @audit
```
- Choose a degree-1 polynomial with `q(1) = s_old` (the old root's secret, from the owner state) and a random `q(0)`. Share the extra rule from `q(2)`.
- Upload only the new pieces. **Nothing old changes** (`diff_ciphertexts` shows 0 changed).
- The paper allows any threshold for the new root. **This code allows only AND.**
- **Why only AND? A real attack.** If the new root were `OR(old root, intern)`, an OR polynomial is a constant. So the new secret equals the old secret. An intern who meets the OR could then read the **old top-secret level**. The test `test_external_or_is_refused_and_would_really_leak` does this leak on purpose (with a private flag) and shows that the public function refuses it.

**(b) Internal extension, attach (no update).** Make an **existing** node a new level. Example: "I have a new file for exactly `(doctor or nurse) and cardiology`, and that node is already in the tree." Only the new level's header and file are added.

**(c) Internal extension, graft and widen (no update).** Add a new branch under a gate and keep its polynomial: `t of n` becomes `t of n+1`. The new child's share is `q(n+1)`. Nothing old changes. But access is **wider**: the new branch is one more way to meet the gate. Example: adding `pharmacist` under `(doctor or nurse)` lets pharmacists read the summary.

**(d) Internal extension, graft and tighten (small update).** "The report must now also need `hipaa_trained`." The gate becomes `t+1 of n+1`.
- Share the gate again with a **new polynomial that has the same `q(0)`**. Everything above the gate stays the same, because its secret is the same.
- Everything below the gate gets new shares. Those leaves are recomputed. Levels inside get a new `C_i`, and their **same `DEK` is wrapped again**.
- **File data is never locked again.** This is why we use the two-key design.
- **Edge case:** you cannot take back what someone already downloaded. Anyone with the old package keeps the old access. This is true for all encryption. Removing users needs other methods.

### 4.5 What the paper says, and where this code differs

I read the whole paper (section IV) and compared it with this code. In short: **the hierarchy, the tree method, and the extension steps match. The equations are a different but equal form.**

| Topic | Paper | This code | Simple reason |
|---|---|---|---|
| Pairing | one group `G0` | two groups G1 and G2 (BLS12-381) | A modern, safer curve. Each piece must be put in G1 or G2 so the formulas still cancel. |
| User key | `D = g^alpha h^r`, ... | BSW07 form `D = g2^((alpha+r)/beta)`, ... | Both put a new random `r` in every key. The comparison scheme needs BSW07 keys, so using them for both is fair. |
| Hiding the file key | a random GT element `R'`, saved as `C1 = R' * e(g,g)^(alpha*sigma)` | the key is hashed straight from `e(g,g)^(alpha*sigma)` | Saving a GT element needs a function our library does not have. Hashing is the standard equal idea. It gives smaller packages. |
| Proof | IND-CCA, random oracle, CBDH, needs an IND-CCA symmetric cipher | not re-proved. AES-GCM catches every change we tried | Our key step differs, so the paper's theorem does not directly apply. Do not claim it. |
| What the owner keeps | only the secret `sigma` of each non-leaf node (locked and stored in the cloud) | all polynomials and file keys. `seal()` locks them for cloud storage. | **A gap in the paper:** adding a branch under a gate (case 1) needs the gate's **whole** polynomial, not only `sigma`. |
| New root in external extension | any threshold | AND only | Other thresholds leak the old top level (see 4.3). |
| Making a gate stricter (case 2) | locks the **file data** again for every changed node | wraps only the 32-byte file key again | Because of the two-key design, big files are never locked again. |
| Speed | 10 files: about 23 s separate vs about 5 s together | 135 ms vs 30 ms (**4.5x**, the same ratio) | Different language and curve, same behaviour. |

**Lesson:** when you implement a paper, write down **every** place you differ, and **why**. Interviewers ask about exactly this.

---

## 5. Code walk-through

```
src/ehcpabe/
  pairing.py    the maths engine (G1, G2, GT, pairing, hashing)
  sss.py        polynomials and Lagrange (section 2.6)
  policy.py     rule reader, tree, and "who can open what" checker
  symmetric.py  HKDF and AES-GCM
  keys.py       data types and JSON save/load
  authority.py  Setup and KeyGen
  encrypt.py    locking
  decrypt.py    opening
  extend.py     the 4 extension operations and the diff
  errors.py     PolicyError, AccessDenied, IntegrityError, ExtensionError
```

### `pairing.py`
- `PairingGroup` is a plain interface. The other files call `grp.g1_mul(P, k)` and never a library directly. So the library can be swapped.
- `ArkworksGroup` (default) uses `py_arkworks_bls12381` (Rust, about 1 ms per pairing). `PyEccGroup` is a slow fallback written in pure Python (about 400 times slower). Choose it with `EHCPABE_BACKEND=pyecc`.
- `gt_pow`: the library has no "GT to a power". So we wrote **4-bit window square-and-multiply**: we prepare `a^0` to `a^15`, then handle the exponent 4 bits at a time.
- `gt_inv(a) = a^(r-1)`: in a group of size `r`, `a^r = 1`, so `a^(r-1)` is the inverse.
- `multi_pair([P1,P2],[Q1,Q2])` gives `e(P1,Q1) * e(P2,Q2)` with one shared final step. It is faster than two separate pairings.
- `g1_from_bytes` and `g2_from_bytes` check the point (section 2.4).
- `ATTR_DST` is the domain tag for hash-to-curve. If you change it, every `H(attribute)` changes, and old packages stop opening.

### `sss.py`
- `random_poly(constant, degree, r)` gives `[secret, random, random, ...]`.
- `eval_poly(coeffs, x, r)` uses Horner's rule.
- `lagrange_coeffs(xs, z, r)` gives the numbers `L_i(z)` from section 2.6. `z = 0` gets the secret. `z = child number` is used when going down.
- `interpolate_coeffs` and `poly_with_constraints` build a polynomial through chosen points, with the rest random. Extension needs this ("`q(1)` must equal `s_old`" and "`q(0)` must stay, but the degree grows").

### `policy.py`
- **Grammar** (recursive descent, one function per rule): `expr` (ORs), then `and_expr` (ANDs), then `atom` (brackets, `t of (...)`, `@label(...)`, or an attribute). `and_expr` is inside `expr`, so **AND binds tighter than OR**: `a or b and c` means `a or (b and c)`.
- `Node` has a stable unique `id` (`n0, n1, ...`), `threshold`, `children`, `attr` (leaves only), and `label` (transport nodes only).
- **Why stable ids?** Extensions add nodes. Old leaves must keep their names, so we can prove "`leaf:n3` did not change".
- `validate()` checks `1 <= t <= n`, unique labels, label spelling, at most 4096 nodes (a guard against huge input), and that leaves have no children.
- `make_plan(tree, attrs)` is the **checker without any crypto**: it finds nodes satisfied from below, then nodes known from above. `accessible_levels()` returns the levels a set of attributes can open.
- `derived_access_risks(tree)` finds levels that sit under a non-AND gate (section 4.2).

### `authority.py`
- `setup()` returns `(PublicKey, MasterKey)`. `random_scalar()` is never 0, because `beta` needs an inverse.
- `keygen()` cleans attribute names (lower case, checks spelling), then computes `D, D_j, D'_j` as in 3.2. **A new `r` on every call = one `r` per user.**
- `hash_attr()` is cached, because `H("cardiology")` is always the same.

### `encrypt.py`
- `share_subtree(...)` splits the secret down the tree and saves every polynomial (these become the owner state).
- `leaf_components(...)` gives `C_y` and `C'_y`.
- `level_header(...)` gives `C_i`, `Z_i = Y^(s_i)`, `KEK`, and the wrapped `DEK`.
- `make_level(...)` makes a new `DEK`, the header, and `file = AES-GCM(DEK, file, aad = id + label + name)`.
- `encrypt(pk, policy, files)` checks that **files and labels match exactly**, checks for risky trees, runs all the steps, and returns `(Ciphertext, OwnerState)`.

### `decrypt.py`
- It makes the plan first. If a wanted level cannot be reached, it raises `AccessDenied` **before** any slow pairing.
- `_Evaluator.value(node)` caches results, so each leaf is paired **once** even if 10 levels use it:
  - leaf: `multi_pair([C_y, -D'_j], [D_j, C'_y])`
  - satisfied gate: join the first `t` satisfied children at 0
  - node known from above: join the parent's points at this node's number
- Level key: `Z = e(C_i, D) * (A inverse)`, then `KEK`, then `DEK`, then the file. If any GCM check fails, it raises `IntegrityError`.

### `extend.py`
Every function **copies** its input and returns `(new_ct, new_state, report)`. The old version stays safe. `diff_ciphertexts(old, new)` compares every piece **byte by byte** and reports `unchanged / changed / added / removed`.

### `keys.py`
- `PublicKey` stores `h` and `g1^alpha`. It computes `Y = e(g1^alpha, g2)` when needed. (The Rust library cannot load a GT value from bytes.)
- `Ciphertext.size_breakdown()`: `abe_overhead` = leaf bytes + level headers. This is what we compare.
- `Ciphertext.from_dict()` checks every point **and** the structure (`check_consistency`): every leaf has pieces, and every label points to the right node.
- `OwnerState.seal(key)` and `unseal(key, blob, ct_id)` lock and unlock the owner state with AES-GCM.

### `baseline/cpabe_bsw07.py`
Plain BSW07, one package per file, with the **same** library and AES-GCM, so the comparison is fair. `level_policies()` cuts the one tree into one rule per file.

---

## 6. Edge cases

| # | Situation | What happens | Where |
|---|---|---|---|
| **Rule language** ||||
| 1 | empty rule | `PolicyError` | `_Parser.__init__` |
| 2 | brackets do not match: `(a` or `a)` | `PolicyError` | `take(")")`, `parse()` |
| 3 | `a b` (no operator) | `PolicyError` | `parse()` |
| 4 | `4 of (a, b, c)` or `0 of (...)` | `PolicyError` (need 1 <= t <= n) | `atom()`, `validate()` |
| 5 | `Doctor` and `doctor` | same attribute (lower case) | `normalize_attr` |
| 6 | an attribute called `and`, `or`, or `of` | `PolicyError` (reserved words) | `normalize_attr` |
| 7 | characters like `&`, `!`, or spaces inside a name | `PolicyError` | tokenizer |
| 8 | same label twice: `@x(a) and @x(b)` | `PolicyError` | `validate()` |
| 9 | two labels on one node: `@x(@y(a))` | `PolicyError` | `atom()` |
| 10 | same attribute in two leaves | allowed. The key piece `D_a` is used for both. | natural in tree ABE |
| 11 | huge rule (over 4096 nodes) | `PolicyError` | `validate()` |
| 12 | `1 of (a,b)` and `2 of (a,b)` | printed as `a or b` and `a and b` | `to_string()` |
| **Keys** ||||
| 13 | user with **no** attributes | key has only `D`. Every open gives `AccessDenied`. | `test_hospital_levels` |
| 14 | the same attribute twice in a key request | treated as a set, so it counts once | `keygen` |
| 15 | key from **another authority** | rule looks met, but `IntegrityError` | `test_key_from_another_authority` |
| 16 | key joined from several users | `IntegrityError` | collusion tests |
| **Locking** ||||
| 17 | rule with no `@label` | `PolicyError` (nothing to lock) | `encrypt` |
| 18 | file list misses a label, or has an extra one | `PolicyError` that lists both | `encrypt` |
| 19 | empty file `b""` | works | `test_single_leaf_policy_and_empty_file` |
| 20 | 1 MiB file | works. Only AES time grows. | `test_named_files_and_large_body` |
| 21 | rule is one attribute, `@only(admin)` | works | same test |
| 22 | same files locked twice | different packages each time | randomness test |
| **Opening** ||||
| 23 | ask for a level you cannot reach | `AccessDenied` **before** any pairing | `decrypt` |
| 24 | ask for a level that does not exist | `KeyError` | `decrypt` |
| 25 | reach a level only through a higher one | opens (only on trees you allowed) | `test_downward_derivation...` |
| 26 | several ways to meet a gate | uses the first `t` met children (always the same choice) | `_Evaluator.value` |
| **Changed or broken input** ||||
| 27 | one bit changed in file, nonce, or wrapped key | `IntegrityError` | `test_tampering_is_detected` |
| 28 | a leaf point replaced by another valid point | `IntegrityError` | same |
| 29 | tree edited (attribute renamed, threshold lowered) | `IntegrityError` | same |
| 30 | file name changed | `IntegrityError` (it is in the AAD) | same |
| 31 | a level copied from another package | `IntegrityError` | `test_level_swap...` |
| 32 | two levels swapped or renamed | `IntegrityError` | `test_level_rename...` |
| 33 | whole package re-randomised (`s` to `s+t`) | `IntegrityError` | `test_homomorphic...` |
| 34 | garbage bytes or a point outside the safe group | `ValueError` when loading | `test_invalid_point...` |
| 35 | leaf or level removed from the JSON | `IntegrityError` when loading | `test_structural_mismatch...` |
| **Extension** ||||
| 36 | external extension with OR | cannot be done through the public function (always AND). The leak is shown in a test. | `test_external_or...` |
| 37 | attach to a node that is already a level | `ExtensionError` | `test_internal_attach_errors` |
| 38 | attach or graft to a node id that does not exist | `ExtensionError` | same |
| 39 | new label equal to an old label | `ExtensionError` | same |
| 40 | graft under a **leaf** | `ExtensionError` | `test_graft_errors` |
| 41 | `label` without `data` (or the other way) | `ExtensionError` | same |
| 42 | `@labels` inside the added rule | `ExtensionError` (use `label=`) | same |
| 43 | owner state from a different package | `ExtensionError` | `test_state_mismatch...` |
| 44 | extend many times | works. Ids stay unique. | `test_external_extension_can_be_repeated` |
| 45 | tighten, then extend again | works (the state is updated) | `test_graft_tighten...` |
| 46 | users who downloaded before tightening | keep their old access (cannot be undone) | documented |
| 47 | a level under a non-AND gate, like `@top(@a(x) or y)` | `PolicyError` or `ExtensionError`, unless `allow_derived_access=True` | `test_derived_access_is_refused_by_default` |
| 48 | attach a level to a node under an OR gate (like the `nurse` leaf) | `ExtensionError`, same reason | `test_graft_that_creates_derived_access...` |
| 49 | owner state stored in the cloud | use `state.seal(key)`. A wrong key, wrong package id, or one changed byte gives `IntegrityError`. | `test_sealed_owner_state_roundtrip_and_tamper` |

---

## 7. The tests

Run `make test` (107 fast tests) or `make test-all` (108 tests, with the slow pure-Python backend).

- **`test_correctness.py` (51)**
  - rule reader: good rules round-trip, 16 bad rules are refused
  - secret splitting and joining
  - `test_hospital_levels`: the access table from part 1, for 10 attribute sets
  - `test_random_policies_match_symbolic_oracle`: **100 random rules and attribute sets**. The real crypto opens exactly what the plain-logic checker predicts. This one test is strong proof that the scheme works for any tree.
  - save and load as JSON, same access as BSW07, risky rules refused
- **`test_extend.py` (14):** old data unchanged byte by byte, the OR leak, widen and tighten, refusal of risky changes, sealed owner state, error cases.
- **`test_edge_cases.py` (20):** the edge cases from part 6 that need their own test: same attribute twice, duplicate and mixed-case attributes, reserved words, huge rules, non-bytes files, stable choice among satisfied children, old copy after tightening, no attributes, and "opening never changes the package".
- **`test_security.py` (23):** wrong users, 2 or 3 users joining keys, key from another authority, 10 ways of changing data, swapped and renamed levels, the re-randomising attack, bad curve points, and the pure-Python backend.

**To write a new test**, use the `keys` fixture (one authority per session) or `hospital` (a ready 3-level package) from `tests/conftest.py`.

---

## 8. Reading the speed results

- **Lock time vs levels:** our scheme grows slowly (one leaf and one header per new level). BSW07 grows **fast**, because each file repeats the whole lower rule. With 10 levels we are **4.5x** faster.
- **Open time vs levels:** an even bigger gap (**5.4x**), because we pair every shared leaf **once** and reuse it. BSW07 pairs it again for every file.
- **Size:** 19 leaves against 145 leaves means **82.6% smaller**.
- **k = 1:** both are equal. With one level our scheme **is** BSW07. This is a good sanity check.
- **Extension:** external extension always takes about 2.5 ms. Making the **top** gate stricter is the worst case. It costs about as much as locking everything again, but it **still never locks file data again**.
- The error bars are the spread over 5 runs. The exact times depend on your computer. The **ratios** are what to quote.

---

## 9. How to explain this to others

### 30 seconds (for a non-technical person)
"I built a system where cloud files are locked so that the **access rule is part of the lock**. A nurse's key opens the summary. A cardiologist's key opens the report too. Nobody, not even the cloud company, can skip the rule. I built a 2022 research paper that locks a whole set of files in one package, and lets you add new files later without locking the old ones again. It is 4.5 times faster and 83% smaller than locking each file alone."

### 2 minutes (for a technical interviewer)
1. **Problem:** attribute-based access in an untrusted cloud.
2. **CP-ABE:** the rule goes in the ciphertext, attributes go in the key. It works when the attributes meet the rule. This is enforced by **pairings** and **Shamir secret sharing in the exponent**.
3. **Joined keys:** each key has its own random `r`, so keys cannot be mixed.
4. **Hierarchy:** one tree with marked "transport nodes". The leaf pieces are shared by all files. With 10 levels it is 4.5x faster and 83% smaller.
5. **Extension:** add levels above (AND only, because OR leaks, and I show the leak in a test) or inside the tree. Making a gate stricter renews only that subtree and re-wraps 32-byte keys, never the files.
6. **Engineering:** BLS12-381 with Rust, a two-key design with HKDF and AES-GCM, and 108 tests that include changed data and a re-randomising attack.
7. **Honesty:** I compared my code with the paper. Two parts differ, and I do not claim the paper's proof.

### 10 minutes (whiteboard)
1. Draw the hospital table (part 1). Ask: "how do we give each person the right access when the server is not trusted?"
2. Draw the tree (4.1). Leaves are attributes, gates are thresholds.
3. Explain Shamir with the mod 11 example (2.6): "a gate is a polynomial, children hold points".
4. Write `e(g^a, g^b) = e(g,g)^(ab)` and say: "this is the one multiplication we need".
5. Write the cancelling of the decryption (3.2), first a leaf, then the root.
6. Joined keys (3.3): "different people's paint colours never match".
7. Hierarchy: "same leaves, many locks, one lock per transport node".
8. Extension: draw the new `AND(old root, board_member)` root, and show why OR leaks.
9. Show the speed graphs.

### Pictures that help
- **ABE** is a lock that opens only for a key with the right badges. The rule is printed inside the box, and nobody at the post office can change it.
- **Secret sharing** is a treasure map torn into pieces. Any 2 of 3 pieces show the treasure. One piece shows nothing.
- **Joined keys fail** because each worker's badges are welded to their own badge holder. You cannot move a badge to another person's holder.
- **Hierarchy** is a building with rooms inside rooms. The lobby, the ward, and the records room share the same front doors. You do not build three buildings.

### Interview questions and answers

**Q1. CP-ABE vs KP-ABE?** In CP-ABE the rule is in the data and the attributes are in the key. So the **data owner** controls access. This suits cloud sharing. In KP-ABE the rule is in the key. So the **key issuer** controls access.

**Q2. How does ABE stop users joining keys?** Each key has its own random `r` inside `D` and every `D_j`. Opening needs `e(g,g)^(r*s)` with one single `r`. Pieces from two people have different `r` values, and they never cancel.

**Q3. What does "hierarchical" add?** Files with nested rules are locked under one tree. The shared parts (leaf pieces) are made and stored once. Cost grows in a straight line, not as a square.

**Q4. What is a pairing, and why does ABE need it?** A function `e(g^a, h^b) = e(g,h)^(ab)`. ABE must combine the package's secret `s` with the key's secrets. That means multiplying two hidden numbers. Normal group operations can only add them.

**Q5. What does IND-CCA in the random oracle model mean?** An attacker cannot tell which of two messages was locked, even if they can ask for the opening of other packages. "Random oracle model" means the proof treats hashes as perfectly random. In my code, protection against changes comes from AES-GCM and a key tied to the package, and I test more than 10 attacks. The paper has the formal proof.

**Q6. How do you remove a user (revocation)?** This is a known weak point of ABE. Options: short-lived keys (for example `valid_2026_q1`) with regular new keys; proxy re-encryption in the cloud; locking the affected packages again (with my design only the 32-byte `DEK` needs re-wrapping); revocation lists. Each one trades complexity against how fast access ends.

**Q7. How is this like RBAC or ABAC in an IAM product?** The ideas are the same (attributes, rules, roles). The difference is **who enforces them**. In IAM or ABAC a trusted server checks and then releases data. In CP-ABE the **maths** enforces it, even if storage is stolen. In real systems you can use both: the identity provider decides which attributes you get (this is KeyGen), and ABE protects the stored data.

**Q8. Why AES-GCM and not ABE on the whole file?** ABE locks only one group element, it is slow, and the package would be big. Hybrid encryption is standard: ABE protects a 32-byte key, AES locks gigabytes. GCM also checks integrity.

**Q9. Why must external extension use AND?** With OR, the new root's polynomial is a constant equal to the old root's secret. Anyone who meets only the new branch can read the old top level. My test shows this leak.

**Q10. Why BLS12-381 and not the paper's curve?** It has modern 128-bit security, a fast Rust library, and standard hash-to-curve. It is Type 3, so I put each piece in G1 or G2 so every pairing still cancels.

**Q11. Where does your code differ from the paper?** The user key form (BSW07 form) and the way the file key is hidden (hashed, not a masked random GT element). Also I keep full polynomials in the owner state (the paper needs this for case 1 but keeps only `sigma`), I allow only AND for the new root, and I re-wrap only the `DEK` when tightening. All are listed in `docs/DESIGN.md` section 6.

---

## 10. Word list

| Word | Meaning |
|---|---|
| **AA** | Attribute Authority: the trusted party that runs Setup and makes keys |
| **AAD** | extra plain data that AEAD protects but does not hide |
| **AEAD** | locking that also checks integrity, like AES-GCM |
| **AES** | the standard fast symmetric cipher. We use 256-bit keys. |
| **ABAC / RBAC** | attribute-based / role-based access control, done by a server |
| **Access tree** | a rule drawn as a tree of gates and attribute leaves |
| **Attribute** | a fact in a user's key (`doctor`, `dept:cardiology`) |
| **CBDH** | the hard problem: get `e(g,g)^(abc)` from `g^a, g^b, g^c` |
| **Bilinear** | `e(g^a, h^b) = e(g,h)^(ab)` |
| **BLS12-381** | the curve we use (about 128-bit security) |
| **BSW07** | Bethencourt, Sahai, Waters 2007. The first practical CP-ABE. Our comparison. |
| **Ciphertext (CT)** | the locked package: tree, leaf pieces, level headers, locked files |
| **Collusion** | users joining keys to get more access than any one has |
| **CP-ABE / KP-ABE** | ciphertext-policy / key-policy ABE |
| **CPA / CCA** | two levels of attack strength in security definitions |
| **DEK / KEK** | the key that locks a file / the key that locks another key |
| **Discrete log** | finding `x` from `g^x`. Very hard. |
| **Domain separation** | labelling hash inputs so different uses never clash |
| **EH-CP-ABE** | Extendable Hierarchical CP-ABE (Xiao et al. 2022). This project. |
| **External extension** | adding a new level **above** the old tree (no update) |
| **FH-CP-ABE** | File Hierarchy CP-ABE (Wang et al. 2016). The older scheme. |
| **G1, G2, GT** | the two source groups and the target group of the pairing |
| **Gate** | an inner tree node: "t of n children" |
| **Generator** | the point whose powers make the whole group |
| **GCM tag** | the 16-byte check value. If it fails, data was changed. |
| **Hash-to-curve** | hash a string to a curve point (RFC 9380) |
| **HKDF** | a key maker based on HMAC (RFC 5869) |
| **Hybrid encryption** | public-key maths for a key, symmetric maths for the data |
| **IND-CPA / IND-CCA** | security definitions based on "cannot tell which message" |
| **Internal extension** | adding or changing a level **inside** the tree (attach or graft) |
| **Lagrange interpolation** | getting a polynomial's value from enough points |
| **Leaf pieces** | `(C_y, C'_y)`: the package pieces for one attribute leaf |
| **LSSS** | linear secret sharing scheme (matrix form of rules) |
| **Malleable** | a package can be turned into another related valid one |
| **Master key (MSK)** | the authority's secret. It can make any key. |
| **Monotone** | more attributes never reduce access |
| **Nonce** | a number used only once (the GCM start value) |
| **Order (r)** | the number of elements in the group (a 255-bit prime) |
| **Owner state** | the owner's private polynomials and DEKs, needed to extend later |
| **Pairing** | the special function `e` |
| **Policy** | the rule that says who can open (`doctor and cardiology`) |
| **Public key (PK)** | `(h = g1^beta, g1^alpha)`. Anyone can lock with it. |
| **Random oracle** | an ideal perfect hash used in proofs |
| **Revocation** | removing a user's access. Hard in ABE. |
| **Scalar** | a number mod `r` used as an exponent |
| **Secret key (SK)** | a user's key: `D` and `(D_j, D'_j)` for each attribute |
| **Shamir secret sharing** | split a secret with a polynomial so that `t` shares get it back |
| **Share** | `q(i)`: one point of the polynomial, given to child `i` |
| **Subgroup check** | checking that a point is in the safe group |
| **Threshold** | the `t` in "t of n" |
| **Transport node** | a tree node where one file's rule is complete, written `@name` |
| **Type-3 pairing** | G1 and G2 are different, with no easy link |
| **Wrap** | lock a key with another key |
| **Zr** | the integers mod `r` |

---

## 11. Exercises

1. Take `q(x) = 4 + 5x` mod 13. Find the shares for children 1 and 2, then get `q(0)` back with Lagrange. *(Answer: q(1) = 9, q(2) = 14 mod 13 = 1. L1(0) = 2, L2(0) = -1. So 2*9 - 1 = 17 = 4. Correct.)*
2. Show by hand that `e(C_y, D_j) * e(-D'_j, C'_y) = e(g1,g2)^(r*q)`. Which part cancels? Why must `D_j` and `D'_j` use the **same** `r_j`?
3. For `@top(@low(x) or z)`, which levels can a user with only `{z}` read? *(Answer: both. In an OR gate every child has the same secret. Our code would refuse this rule unless you allow it.)*
4. How many leaf pieces do our scheme and BSW07 keep for the hospital rule? *(Answer: 4 and 2+3+4 = 9.)*
5. Why does `extend_external` refuse OR? Write the polynomial for `OR(old, x)`.
6. After making the report gate stricter, which package pieces change? Check your answer with `make demo`, step 8.
7. Run `EHCPABE_BACKEND=pyecc make test-all`. Compare the speed. Why is it slower?
8. Change one character of `ATTR_DST` in `pairing.py`. Try to open an **old** saved package. What happens, and why?
