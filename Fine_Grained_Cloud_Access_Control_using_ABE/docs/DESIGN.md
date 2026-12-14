# Design notes

This file explains how the scheme is built. Every formula here is also in the code. The file name is given next to it.

**Words used:**

- `e : G1 x G2 -> GT` is the *pairing*. It is a special maths function. We use the BLS12-381 curve.
- `r` is a big prime number (255 bits). All secret numbers are "mod r" (they wrap around at r).
- `g1` and `g2` are fixed starting points on the curve.
- `H(name)` turns an attribute name into a curve point (RFC 9380 hash-to-curve).
- `g^x` means "multiply the point g by the number x". In code this is `group.g1_mul(g1, x)`.

---

## 1. Who does what

```
              +---------------------+
              | Attribute Authority |  Setup() -> PK, MSK      (MSK stays secret)
              |        (AA)         |  KeyGen(MSK, attributes) -> user key SK
              +----------+----------+
        PK is public      |  SK goes to each user in secret
      +-------------------+--------------------------+
      v                   v                          v
+-------------+    +--------------+  download   +-------------+
| Data Owner  |--->| Cloud Server |------------>|    Users    |
| Encrypt     | CT | (stores only | ciphertext  | Decrypt with|
| Extend      |    |  locked data)|             | their SK    |
+-------------+    +--------------+             +-------------+
  keeps the private "owner state"
```

| Who | Trusted? | Holds | Does |
|---|---|---|---|
| Attribute Authority | fully trusted | `MSK` (main secret) | makes user keys |
| Data Owner | trusted for its own data | `PK` and the owner state | locks files, adds new levels |
| Cloud Server | honest but curious: stores data, tries to read it | only locked data | stores and serves data. **Never sees plain files or keys.** |
| User | not trusted, may team up with others | `SK` for some attributes | opens every level its attributes allow |

## 2. The demo example (hospital, 3 levels)

| Level | File | Who can read it |
|---|---|---|
| full | full record (most secret) | (doctor or nurse) and cardiology and senior |
| report | diagnosis report | (doctor or nurse) and cardiology |
| summary | discharge summary | doctor or nurse |

All three levels are in **one tree**. A node marked `@name` is a **transport node**. It is the place where one level's rule is complete.

```
                 @full  AND
                 +--------+-----------+
           @report AND              senior
           +------+-------+
     @summary OR          cardiology
       +---+---+
    doctor   nurse
```

Rule text for this tree (read by [policy.py](../src/ehcpabe/policy.py)):

```
@full( @report( @summary(doctor or nurse) and cardiology ) and senior )
```

## 3. The algorithms

### 3.1 Setup (authority) - `authority.py`, `setup()`
```
pick random numbers alpha, beta
PK  = ( h = g1^beta ,  g1^alpha )
MSK = ( alpha , beta )
```

### 3.2 KeyGen (authority) - `authority.py`, `keygen(pk, msk, S)`
```
pick a random r                          (new for every user)
D = g2^((alpha + r) / beta)
for each attribute j in S:
    pick a random r_j
    D_j  = g2^r * H(j)^(r_j)
    D'_j = g1^(r_j)
SK = ( S, D, all D_j and D'_j )
```
The number `r` is new for each user. This is what stops users from joining keys (see 5.3).

### 3.3 Encrypt (data owner) - `encrypt.py`
Input: one tree with transport nodes, and one file per transport node.

1. **Split a secret down the tree.** Each gate gets a random polynomial. A gate that needs `t` of `n` children gets a polynomial of degree `t-1`. The root's secret is random. Child number `i` gets the value `q_parent(i)` as its own secret.
2. **Lock pieces for each attribute (leaf).** Make them **once**. **All levels share them.**
   `C_y = g1^(q_y(0))` and `C'_y = H(attribute)^(q_y(0))`
3. **Lock data for each level `i`.** Let `s_i` be the secret of that level's transport node.
   ```
   C_i   = h^(s_i)
   Z_i   = Y^(s_i)           (Y = e(g1,g2)^alpha. Never stored.)
   KEK_i = HKDF-SHA256( Z_i, salt = ct_id, info = "EHCPABE/v1/kek" + label + C_i )
   DEK_i = a new random 256-bit key
   W_i   = AES-GCM( KEK_i, DEK_i )     the locked file key
   B_i   = AES-GCM( DEK_i, file_i )    the locked file
   ```
4. **Output.** The locked package `CT` goes to the cloud. The **owner state** (all polynomials and all `DEK`s) stays with the owner. The owner needs it to extend the package later.

Why two keys (`KEK` and `DEK`)? To change a policy later we only re-lock a small 32-byte `DEK`. We never touch the big file.

### 3.4 Decrypt (user) - `decrypt.py`

- **At a leaf** where the user has the attribute: `e(C_y, D_j) * e(-D'_j, C'_y) = e(g1,g2)^(r * q_y(0))`. The `H(attribute)` parts cancel. This is one multi-pairing.
- **At a gate:** if the user knows at least `t` children, join them with Lagrange interpolation "in the exponent". The result is `e(g1,g2)^(r * q_x(0))`.
- **Going down:** if a gate is fully known, we can compute its children too. So a user who can open a higher level also gets the levels below it.
- **At a level:** `e(C_i, D) / e(g1,g2)^(r * s_i) = e(g1,g2)^(alpha * s_i) = Z_i`. Then `Z_i -> KEK_i -> DEK_i -> file`. If an AES-GCM check fails, the code raises `IntegrityError`.

### 3.5 Extension (data owner) - `extend.py`

| Operation | Paper name | What changes in the cloud | Old pieces touched |
|---|---|---|---|
| `extend_external` | External extension | New AND root above the old tree. New level and new leaf pieces are added. | none |
| `extend_internal_attach` | Internal extension, no update | An old node becomes a new level. Only `C`, `W`, `B` are added. | none |
| `extend_internal_graft`, `tighten=False` | Internal extension, no update | A new branch is added under a gate (`t of n` becomes `t of n+1`). | none |
| `extend_internal_graft`, `tighten=True` | Internal extension, small update | A gate becomes `t+1 of n+1`. Leaves and levels under that gate are renewed. File data is not locked again. | only under that gate |

**Why external extension must use AND.** If the new root were OR, the new root and the old root would get the same secret. Anyone who meets only the new branch could then read the old, more secret level. The code refuses this. One test checks the refusal. Another test shows the leak really happens when you build the OR by hand.

**Why some rules are refused.** A gate with `t < n` gives all its children's secrets to anyone who meets that gate through other children. If a level sits under such a gate, people outside its own rule could read it. `derived_access_risks()` finds these trees. `encrypt()` and the extensions refuse them unless you pass `allow_derived_access=True`.

## 4. Safety goals and tests

| Goal | How | Test file |
|---|---|---|
| Correct access | Lagrange joining in the exponent | `test_correctness.py` |
| Only the right users read | the blinding value cannot be removed without the attributes | wrong-user tests |
| Users cannot join keys | a new random `r` in every key | joined-keys test |
| Changed data is caught | AES-GCM on both the file key and the file. HKDF is tied to `ct_id`, the label and `C_i`. | bit-flip tests |
| Safe extension | old pieces never change. External root is AND only. | `test_extend.py` |
| Bad points rejected | every point is checked when loaded | bad-point test |

## 5. Security notes

1. **CBDH assumption.** Given `g, g^a, g^b, g^c`, it is hard to compute `e(g,g)^(abc)`. The paper proves its scheme is IND-CCA secure (in the random oracle model) under this assumption. It also needs the symmetric cipher to be IND-CCA (Theorem 1).
2. **What this code gives.** The pairing part is CPA secure, like BSW07. Changed data is caught by AES-GCM and by a key that is tied to the package. This is a practical protection. It is **not** the paper's proof. The paper hides a random group element `R'` and hashes `C1, C2, R'` to get the key. This code hashes `Y^s` directly. So the paper's Theorem 1 is not claimed here (see 6.1).
3. **Joined keys.** Alice has `r_A` and Bob has `r_B`. Joining their pieces mixes `r_A` and `r_B`. The result matches neither person's blinding value, so the key that comes out is wrong and AES-GCM rejects it.
4. **Not solved (same as the paper):** removing a user (revocation), hiding the rule, and the authority being able to open everything.

## 6. The paper and this code (checked against the full text of Xiao et al. 2022)

I read the full paper after writing the first version, and compared it with section IV. **The hierarchy idea, the tree and polynomial method, external extension, and both internal extension cases match.** The differences are below, each with a reason.

### 6.1 Differences in the equations

| Part | Paper (one group `G0`) | This code (two groups, BLS12-381) | Reason |
|---|---|---|---|
| Public values | `g, h = g^beta, e(g,g)^alpha, H1, H2, (E,D)` | `h = g1^beta`, `g1^alpha` (and `Y = e(g1^alpha, g2)` is computed when loading) | The Rust library cannot load a GT value from bytes. |
| Main secret | `{beta, g^alpha}` | `{alpha, beta}` | Same power: both can make user keys. |
| User key | `D = g^alpha h^r`, `D_i = g^r H1(i)^(r_i)`, `D'_i = h^(r_i)` | `D = g2^((alpha+r)/beta)`, `D_j = g2^r H(j)^(r_j)`, `D'_j = g1^(r_j)` | **I use the BSW07 key form.** Both forms put a new random `r` in each key. Using BSW07 keys lets the comparison scheme use the same keys, so the test is fair. |
| Leaf lock data | `C_y = h^(q_y(0))`, `C'_y = H1(att)^(q_y(0))` | `C_y = g1^(q_y(0))`, `C'_y = H(att)^(q_y(0))` | Follows from the key form. |
| Leaf open | `e(D_i, C_y) / e(D'_i, C'_y) = e(g,g)^(r*beta*q)` | `e(C_y, D_j) * e(-D'_j, C'_y) = e(g1,g2)^(r*q)` | Same cancelling of `H(att)`. |
| Level lock data | `C1 = R' * e(g,g)^(alpha*sigma)`, `C2 = g^sigma`, `C3 = E_K(M)`, `K = H2(C1, C2, R')` for a random `R'` in GT | `C_i = h^s`, key `K = HKDF(Y^s, ct_id, label, C_i)` locks a random file key `DEK`, and `file = AES-GCM(DEK, M)` | Saving `R'` needs saving a GT value, which the library cannot do. Hashing the value directly is a standard equal idea. It also saves about 500 bytes per level. |
| File cipher `(E,D)` | must be IND-CCA | AES-256-GCM (an AEAD, which is IND-CCA) | Matches what Theorem 1 needs. |

**Security claim.** The paper proves IND-CCA under CBDH. This code uses a slightly different (hashed) key step, so **the proof is not claimed for this code.** The tests give practical protection, not a proof.

### 6.2 Differences in the steps

| Topic | Paper | This code | Reason or result |
|---|---|---|---|
| **What the owner keeps** | Only the secret `sigma_x = q_x(0)` of each non-leaf node. It is AES-locked and stored in the cloud as `C_sigma`. | All polynomials and all `DEK`s (`OwnerState`). It can be locked with a key and stored in the cloud (`seal`, `unseal`). | **A gap in the paper.** Internal extension case 1 needs `q_P(0) = q_C(n+1)`. That needs the **whole** polynomial `q_C`, not just `sigma_C`. |
| **New root in external extension** | Any threshold `k_R` | AND only (`k_R = n`) | With `k_R < n`, users who meet `k_R` of the new branches (without the old root) can get `sigma_A`, the old top level. `test_external_or_is_refused_and_would_really_leak` shows this. |
| **Open** | `DecNode` on the subtree of the wanted level only | Same, **and also** going down from a known gate | The maths allows going down, so the code computes all that the maths allows. `encrypt` and the extensions **refuse trees where this gives more than the written rule** (`derived_access_risks`). On accepted trees both behave the same. |
| **Internal case 1** (add a branch, same `k_C`) | Old polynomials stay. New subtree gets `q_P(0) = q_C(n+1)`. | Same (`tighten=False`) | Matches. It *widens* access, so it is refused when levels sit under that gate, unless `allow_derived_access=True`. |
| **Internal case 2** (`k_C` becomes `k_C+1`) | `sigma_C` kept. All polynomials under C are renewed. Every renewed node's `C1, C2, C3 = E_K(M)` is recomputed, **so the file data is locked again.** | Same polynomial steps. Each renewed level gets a new `C_i`. **Only its small `DEK` is re-locked.** File data is not touched. | An improvement, thanks to the two-key design. |
| **Cost of case 2** | grows with the number of renewed attributes (paper Fig. 15) | Same shape (`extension.csv`) | Matches. |

### 6.3 Other choices

| Choice | What I did | Reason |
|---|---|---|
| Curve | BLS12-381 (about 128-bit security). The paper used a 160-bit test curve (JPBC Type A). | Modern and fast. |
| Tree or matrix | Tree with threshold gates | The paper builds on the BSW07 tree. |
| Powers in GT | 4-bit window square-and-multiply | The library has no `GT ** number`. It costs about 1.5 ms. |
| Public `g1^alpha` | Published, and `Y = e(g1^alpha, g2)` is computed when loading. Reason (not a full proof): forging a key needs `g2^alpha`, and nobody can move `g1^alpha` into G2. The paper also keeps `g^alpha` secret in its `MSK`. | The library cannot save a GT value. |
