# Design notes: EH-CP-ABE implementation (Phase 1 deliverable)

This document is the **specification** the code follows. Every equation below appears in code,
and the file and function are named next to it.

Notation: `e : G1 × G2 → GT` is the optimal Ate pairing on **BLS12-381**, a *Type-3*
(asymmetric) pairing. `r` is the prime group order (255 bits), `Zr` is the integers mod `r`,
`g1` and `g2` are fixed generators, and `H : {0,1}* → G2` is RFC 9380 hash-to-curve (a random
oracle). Exponents are written `g^x`, which in code is `group.g1_mul(g1, x)`.

---

## 1. Entities (system model)

```
                ┌──────────────────────┐
                │  Attribute Authority │  Setup() → PK, MSK   (MSK never leaves)
                │        (AA)          │  KeyGen(MSK, S) → SK_user
                └─────────┬────────────┘
             PK (public)  │  SK over a secure channel
        ┌─────────────────┼──────────────────────────────┐
        ▼                 ▼                              ▼
 ┌─────────────┐   ┌──────────────┐  download CT  ┌──────────────┐
 │ Data Owner  │──▶│ Cloud Server │──────────────▶│    Users     │
 │ Encrypt /   │CT │ (honest but  │               │ Decrypt with │
 │ Extend      │   │  curious)    │               │ their SK     │
 └─────────────┘   └──────────────┘               └──────────────┘
   keeps OwnerState (private)
```

| Entity | Trusted? | Holds | Does |
|--------|----------|-------|------|
| Attribute Authority (AA) | Fully trusted | `MSK` | Issues user keys tied to attribute sets |
| Data Owner (DO) | Trusted for its own data | `PK`, `OwnerState` per ciphertext | Encrypts hierarchical files and extends policies |
| Cloud Server (CS) | Honest but curious: stores faithfully, but reads everything it can | Ciphertexts only | Storage and download. **Never sees plaintext or keys.** |
| User | Untrusted, and may collude with other users | `SK` for an attribute set | Decrypts every level its attributes allow |

## 2. Demo hierarchy (hospital record, 3 levels)

```
 Level         File                     Who may read it (effective policy)
 ───────────── ──────────────────────── ───────────────────────────────────────────
 L1 full       full_record (most secret) (doctor or nurse) and cardiology and senior
 L2 report     diagnosis report          (doctor or nurse) and cardiology
 L3 summary    discharge summary         doctor or nurse
```

The **integrated access tree** has one node per gate. The *transport nodes*, marked `@label`,
are the nodes where a level's sub-policy is complete:

```
                 @full  AND(2/2)
                 ┌──────┴────────────┐
           @report AND(2/2)        senior
           ┌──────┴──────┐
     @summary OR(1/2)  cardiology
       ┌───┴───┐
    doctor   nurse
```

Policy-string syntax (parsed by [`policy.py`](../src/ehcpabe/policy.py)):

```
@full( @report( @summary(doctor or nurse) and cardiology ) and senior )
```

## 3. Algorithms

### 3.1 Setup (AA), in [`authority.py`](../src/ehcpabe/authority.py) `setup()`
```
α, β ← Zr*
PK  = ( g1, g2, h = g1^β, Y = e(g1, g2)^α )
MSK = ( α, β )
```

### 3.2 KeyGen (AA), in `authority.py` `keygen(pk, msk, S)`
```
r ← Zr
D = g2^((α + r)/β)                       ∈ G2
for each attribute j ∈ S:  r_j ← Zr
    D_j  = g2^r · H(j)^(r_j)             ∈ G2
    D'_j = g1^(r_j)                      ∈ G1
SK = ( S, D, {D_j, D'_j} )
```
`r` is fresh **per user**. That is the anti-collusion mechanism (§5.3).

### 3.3 Hierarchical Encrypt (DO), in [`encrypt.py`](../src/ehcpabe/encrypt.py)
Input: the integrated tree `T` with transport nodes `tx_1 … tx_k` and files `M_1 … M_k`.

1. **Share a secret down the tree** (Shamir sharing at every gate, as in BSW07). The root gets a
   random polynomial `q_R` of degree `t_R − 1`. Each child `c` gets
   `q_c(0) = q_parent(index(c))`, with its other coefficients random.
2. **Leaf components** (computed **once** and **shared by all levels**, which is the FH-CP-ABE
   saving):
   `C_y = g1^(q_y(0)) ∈ G1`, `C'_y = H(att(y))^(q_y(0)) ∈ G2`.
3. **Level components**, for each level `i`, where `s_i = q_{tx_i}(0)`:
   ```
   C_i  = h^(s_i) = g1^(β s_i)                                 ∈ G1
   Z_i  = Y^(s_i) = e(g1,g2)^(α s_i)                           ∈ GT  (never stored)
   KEK_i = HKDF-SHA256(ikm = Z_i, salt = ct_id,
                       info = "EHCPABE/v1/kek" ‖ label_i ‖ C_i)
   DEK_i ← random 256-bit key
   W_i  = AES-GCM(KEK_i, DEK_i,  aad = ct_id ‖ label_i ‖ "wrap")   (the wrapped DEK)
   B_i  = AES-GCM(DEK_i, M_i,    aad = ct_id ‖ label_i ‖ "body")   (the file body)
   ```
4. Output `CT = (ct_id, T, {C_y, C'_y}, {label_i: C_i, W_i, B_i})` to the cloud, and the private
   `OwnerState = (all polynomials, all DEKs)` to the owner, which is needed later for extension.

The **KEM/DEM split** (pairing-based key → random DEK → file) is what makes "minor updates"
cheap. A policy change only re-wraps a 32-byte DEK and never touches the file body.

### 3.4 Decrypt (User), in [`decrypt.py`](../src/ehcpabe/decrypt.py)
* **Leaf** `y` with `att(y) = j ∈ S`:
  `F_y = e(C_y, D_j) · e(−D'_j, C'_y) = e(g1,g2)^(r·q_y(0))`. This is one multi-pairing; the
  negation replaces a GT division.
* **Gate** `x` (bottom-up): if at least `t_x` children are known, Lagrange-interpolate in the
  exponent: `F_x = Π F_z^(Δ_{i,S}(0)) = e(g1,g2)^(r·q_x(0))`.
* **Top-down derivation:** if a gate is *fully determined* (it has `t_x` known points), its
  polynomial can be evaluated at any child index. Children it did not satisfy directly then
  become known too. This is the *hierarchy* property: whoever satisfies a higher level gets the
  lower levels below it. The code models exactly this, so a test can compare "what the code can
  decrypt" with "what the math allows".
* **Level key:** `e(C_i, D) / F_{tx_i} = e(g1,g2)^(s_i(α+r)) / e(g1,g2)^(r s_i) = e(g1,g2)^(α s_i) = Z_i`.
  Then `KEK_i → DEK_i → M_i`. A failure of either AES-GCM tag raises `IntegrityError`.

### 3.5 Extension (DO), in [`extend.py`](../src/ehcpabe/extend.py)
These operations are why the owner keeps `OwnerState`.

| Operation | Paper term | What changes in the cloud ciphertext | Old components touched |
|-----------|-----------|--------------------------------------|------------------------|
| `extend_external(ct, state, extra_policy, label, file)` | **External extension** | A new root `AND(old_root, extra)` is placed *above* the tree. The new level gets `C_new, W_new, B_new` and leaf components for `extra` only. | **None** (byte-for-byte identical) |
| `extend_internal_attach(ct, state, node_id, label, file)` | **Internal extension (no update)** | An *existing* internal node becomes a new transport node. Only `C_x, W, B` are appended. | **None** |
| `extend_internal_graft(..., tighten=False)` | **Internal extension (no update)** | A new subtree is added under gate `x`, keeping `x`'s polynomial (`t` of `n` becomes `t` of `n+1`). The new child's share is `q_x(n+1)`. New leaves and optionally a new level are appended. | **None** |
| `extend_internal_graft(..., tighten=True)` | **Internal extension (minor update)** | Gate `x` becomes `(t+1)` of `(n+1)`. `x` is re-shared with the **same** `q_x(0)`, so nothing above `x` changes. Only leaves under `x` and levels inside `x`'s subtree are refreshed (DEKs are re-wrapped, file bodies untouched). | Only `x`'s subtree |

**Why external extension must be AND:** if the new root were `OR(old_root, X)` (or any `t`-of-`n`
where `old_root` is not mandatory), a user satisfying only `X` would fully determine the new
root's polynomial and evaluate it at `index(old_root)`. That gives `s_old`, which **leaks the old,
more secret level.** The code refuses this with `ExtensionError`. A test checks the refusal, and a
second test confirms the leak would really happen with a hand-built OR.

## 4. Security goals and how each one is tested

| Goal | Mechanism | Test |
|------|-----------|------|
| Correctness | Lagrange interpolation in the exponent | `tests/test_correctness.py` |
| Fine-grained confidentiality | Without a satisfying set, `e(g,g)^(r s)` cannot be removed | unauthorised-user tests |
| Collusion resistance | Per-user `r` inside `D` and each `D_j` | Frankenstein-key test (keys from 2 users) |
| Integrity / CCA intuition | AES-GCM on both the DEK wrap and the body; HKDF bound to `ct_id`, `label` and `C_i` | Bit-flip tests on every component type |
| Extension safety | No old component changes; AND-only external extension | `tests/test_extend.py` |
| Invalid-point attacks | Subgroup-checked deserialization of G1 and G2 points | Malformed-point test |

## 5. Security notes

1. **CBDH assumption:** given `g, g^a, g^b, g^c`, computing `e(g,g)^(abc)` is hard. BSW07's proof
   is in the generic group model; the paper (P1, Theorem 1) proves IND-CCA in the ROM under CBDH,
   assuming the symmetric cipher `(E, D)` is IND-CCA.
2. **CCA in this code:** the pairing part is CPA (as in BSW07 and FH-CP-ABE). Integrity comes from
   **AEAD on top of a KDF that is a random oracle bound to the ciphertext identity**. That is the
   practical ECIES/hybrid pattern: any tampering with a component the decryptor uses changes the
   derived key and the GCM tag fails. It is **not** a re-implementation of P1's formal IND-CCA
   proof. P1's KEM masks a random `R̂ ∈ GT` and derives `K = H2(C1‖C2‖R̂)`; this code derives its key
   from `Y^s` instead (see §6.1), so P1's Theorem 1 is not claimed for this code.
3. **Collusion:** keys from Alice (`r_A`) and Bob (`r_B`) give leaf values `e(g,g)^(r_A q_1)` and
   `e(g,g)^(r_B q_2)`. Interpolating mixes `r_A` and `r_B`, so the result matches neither user's
   `e(C, D)` blinding.
4. **Not solved (as in the paper):** user revocation, hidden policies (the tree is public), and the
   key-escrow problem (the AA can decrypt everything).

## 6. Paper vs this implementation (checked against the full text of Xiao et al. 2022)

The full paper was read after the first version of this code was written. Everything in §1–§5 was
then compared with Section IV of the paper. Result: **the hierarchy idea, the tree and polynomial
construction (the paper's Eq. 1), external extension, and internal extension Cases 1 and 2 all
match.** The differences are listed here, each with the reason.

### 6.1 Differences in the cryptographic equations

| | Paper (symmetric pairing, `G0`) | This code (Type-3, BLS12-381) | Why |
|---|---|---|---|
| Public parameters | `g, h = g^β, e(g,g)^α, H1, H2, (E,D)` | `h1 = g1^β, g1^α` (so `Y = e(g1^α, g2)`) | The Rust binding cannot rebuild a GT element from bytes, so `Y` is derived on load. |
| Master key | `{β, g^α}` | `{α, β}` | Equivalent: both let the authority form the key. |
| KeyGen | `D = g^α h^r`, `D_i = g^r H1(i)^{r_i}`, `D'_i = h^{r_i}` | `D = g2^((α+r)/β)`, `D_j = g2^r H(j)^{r_j}`, `D'_j = g1^{r_j}` | **BSW07's key form instead of the paper's.** Both give per-user randomness `r` and the same collusion argument. Keeping BSW07's form lets the baseline use identical keys, so the comparison is fair. |
| Leaf ciphertext | `C_y = h^{q_y(0)}`, `C'_y = H1(att(y))^{q_y(0)}` | `C_y = g1^{q_y(0)}`, `C'_y = H(att)^{q_y(0)}` | Follows from the key form above. |
| Leaf decryption | `e(D_i, C_y)/e(D'_i, C'_y) = e(g,g)^{rβ q}` | `e(C_y, D_j)·e(-D'_j, C'_y) = e(g1,g2)^{r q}` | Same cancellation of `H(att)`. |
| Node ciphertext | `C1 = R̂·e(g,g)^{ασ}`, `C2 = g^σ`, `C3 = E_K(M)`, `K = H2(C1‖C2‖R̂)` with a random `R̂ ∈ GT` | `C_i = h^{s}`, key `K = HKDF(Y^s; salt = ct_id, info = label ‖ C_i)` wraps a random DEK; `body = AES-GCM(DEK, M)` | Storing `R̂ ∈ GT` needs GT (de)serialisation, which the arkworks binding lacks. The hashed-key KEM is the standard equivalent. It also makes a ciphertext about 500 bytes smaller per level and lets a minor update re-wrap 32 bytes instead of re-encrypting the file. |
| Hash `H2` | random oracle over `C1‖C2‖R̂` | HKDF-SHA256 over `Y^s`, bound to ciphertext id, level label and `C_i` | The random-oracle role is the same. |
| Symmetric layer | `(E, D)` must be IND-CCA | AES-256-GCM (an AEAD, which is IND-CCA) | Matches the paper's Theorem 1 requirement. |

**Security statement.** The paper proves IND-CCA in the random oracle model under the **CBDH**
assumption, assuming `(E, D)` is IND-CCA (Theorem 1). This code uses a different (hashed) KEM
instantiation, so **that proof is not claimed for this code**. The AEAD layer, the KDF binding and the tests give
practical tamper-resistance (see §4–§5), not a proof.

### 6.2 Differences in the algorithms

| Topic | Paper | This code | Why / consequence |
|---|---|---|---|
| **What the owner keeps** | Only `σ_x = q_x(0)` of each non-leaf node, AES-encrypted and stored in the cloud as `C_σ` | The full polynomial of every node and every DEK (`OwnerState`). It can be sealed with a key and stored in the cloud: `OwnerState.seal / unseal` | **A gap in the paper:** internal extension **Case 1** needs `q_P(0) = q_C(num_C+1)`, which needs the whole polynomial `q_C`, not only `σ_C`. Keeping the polynomials fixes this. |
| **External extension root** | New root `R` with any threshold `k_R`, and `q_R` fixed by `k_R` points including `(index(A), σ_A)` | Only `k_R = n` (AND). Extra branches can be added in one call as an `and` policy | With `k_R < n`, users who satisfy `k_R` of the *new* branches (not `A`) recover `q_R` and so `q_R(index(A)) = σ_A`, the old top level. `test_external_or_is_refused_and_would_really_leak` shows it. |
| **Decrypt** | `DecNode` on the subtree of the wanted level only | Same, **plus** top-down derivation (a determined gate yields its children's secrets) | The mathematics allows derivation, so the implementation computes everything the mathematics allows, and `encrypt` and the extensions **refuse trees where derivation exceeds the written policy** (`derived_access_risks`: a level must have only AND gates above it). On accepted trees the two behaviours are identical. |
| **Internal Case 1** (add a branch, same `k_C`) | Polynomials of `T_C` unchanged, new subtree gets `q_P(0) = q_C(n+1)` | Same (`extend_internal_graft(tighten=False)`) | Matches. It *broadens* access, so the linter refuses it when levels sit under the gate unless `allow_derived_access=True`. |
| **Internal Case 2** (`k_C → k_C+1`) | `σ_C` kept; every polynomial in `T_C` redefined; **every** affected node's `C1, C2, C3 = E_K(M)` recomputed, **so the file data is re-encrypted** | Same polynomial handling; each affected level gets a new `C_i` and **only its DEK is re-wrapped**; file bodies are untouched | An improvement from the KEM/DEM split. |
| Efficiency claim | Case 2 cost grows with the number of updated attributes (their Fig. 15) | Same behaviour (see `extension.csv`: leaves refreshed grows with subtree size) | Matches. |

### 6.3 Other choices
| Decision | Choice | Reason |
|---|---|---|
| Pairing | BLS12-381 (≈128-bit). The paper used JPBC Type A with a 160-bit group order (test level) | Modern security level, fast library. |
| Tree vs LSSS | Access tree with threshold gates | The paper builds on BSW07's tree. |
| GT exponentiation | 4-bit fixed-window square-and-multiply | The binding has no `GT ** scalar`. About 1.5 ms each. |
| Public `g1^α` | Published instead of `Y`, with `Y = e(g1^α, g2)` computed on load. Argument (not a formal proof): forging a key needs `g2^α`, and in a Type-3 pairing nobody can move `g1^α` to G2. The paper's own `MSK = {β, g^α}` likewise keeps `g^α` secret. | The binding cannot serialise GT. |
