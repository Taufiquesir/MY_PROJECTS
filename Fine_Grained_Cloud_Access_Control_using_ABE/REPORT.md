# Evaluation report: EH-CP-ABE vs per-file BSW07 CP-ABE

## 1. Setup of the experiments

| Item | Value |
|------|-------|
| Machine | AMD Ryzen 5 5500U (laptop), Linux, Python 3.12.3 |
| Pairing | BLS12-381 (≈128-bit security), `py_arkworks_bls12381` 0.5 (Rust) |
| Symmetric | AES-256-GCM, HKDF-SHA256 (`cryptography`) |
| Repetitions | Every point is the **mean of 5 runs**; the standard deviation is in the CSVs and shown as error bars |
| File size | 1 KiB per level, so the ABE cost dominates (the AES cost is identical for both schemes) |
| Baseline | BSW07 on the **same** backend, hash and AEAD layer: one independent ciphertext per file, each under that file's full policy |
| Reproduce | `make report` (≈30 s) → `bench/results/` |

**Workload (nested hierarchy).** The lowest level is protected by an AND of 10 base attributes.
Each higher level adds one more attribute:

```
@l1( @l2( @l3( a0 and … and a9 ) and x2 ) and x1 )        (k = 3)
```

So EH-CP-ABE stores `10 + (k-1)` leaves, while the baseline stores
`Σ_i (10 + i - 1) = 10k + k(k-1)/2` leaves (each file repeats the policy of the levels below it).

## 2. Cost model (why the numbers look the way they do)

| Operation | EH-CP-ABE | BSW07 × k files |
|-----------|-----------|-----------------|
| Encrypt | `2·L` exponentiations for the shared leaves + `k·(1 G1 exp + 1 GT exp)` | `2·Σ L_i` + `k·(1 G1 exp + 1 GT exp)` |
| Decrypt (top user) | 2 pairings per *distinct* leaf (memoised) + interpolation + `k` pairings | 2 pairings per leaf **of every file**, so shared leaves are paired again and again |
| Ciphertext | `L·(48+96)` B + `k·(48+60)` B | `Σ L_i·(48+96)` B + `k·(48+60)` B |

Leaves dominate everything, which is why the gain grows with the number of levels.

## 3. Results

### 3.1 Varying the number of hierarchy levels k (Figure: `enc_vs_levels.png`, `dec_vs_levels.png`, `size_vs_levels.png`)

| k | leaves EH / BSW | Enc EH | Enc BSW | speed-up | Dec EH | Dec BSW | speed-up | Size EH | Size BSW | saved |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 10 / 10 | 10.6 ms | 10.0 ms | 0.95× | 24.5 ms | 24.4 ms | 1.00× | 1548 B | 1548 B | 0.0% |
| 2 | 11 / 21 | 11.9 | 20.0 | 1.68× | 29.6 | 57.1 | 1.93× | 1800 | 3240 | 44.4% |
| 3 | 12 / 33 | 14.2 | 31.2 | 2.19× | 34.6 | 84.9 | 2.45× | 2052 | 5076 | 59.6% |
| 5 | 14 / 60 | 20.9 | 56.9 | 2.72× | 45.0 | 149.7 | 3.33× | 2556 | 9180 | 72.2% |
| 7 | 16 / 91 | 23.4 | 84.6 | 3.61× | 55.9 | 233.7 | 4.18× | 3060 | 13860 | 77.9% |
| 10 | 19 / 145 | **30.0** | 135.5 | **4.51×** | **73.9** | 401.8 | **5.43×** | **3816** | 21960 | **82.6%** |

![](bench/results/enc_vs_levels.png)
![](bench/results/dec_vs_levels.png)
![](bench/results/size_vs_levels.png)

**Observations.**
* With **k = 1** the two schemes are identical, as they should be: EH-CP-ABE with one level *is*
  BSW07. The 0.95× is measurement noise (the std is 1.5 ms).
* Encryption cost of EH-CP-ABE grows **linearly and slowly** with `k` (one leaf and one level
  header per level). The baseline grows **quadratically** (each new file re-encodes the whole
  lower policy).
* The decryption speed-up (5.4×) is larger than the encryption speed-up (4.5×). The decryptor
  pairs each shared leaf **once** and reuses the result for every level (memoisation), while the
  baseline pairs it again for every file.

### 3.2 Varying the number of policy attributes n (k = 3)

| n | Enc EH | Enc BSW | speed-up | Dec EH | Dec BSW | speed-up | Size EH | Size BSW | saved |
|---|---|---|---|---|---|---|---|---|---|
| 5 | 8.5 ms | 14.2 ms | 1.67× | 18.4 ms | 32.9 ms | 1.79× | 1044 B | 2052 B | 49.1% |
| 10 | 12.6 | 26.7 | 2.12× | 32.2 | 66.8 | 2.08× | 1764 | 4212 | 58.1% |
| 20 | 20.5 | 50.3 | 2.45× | 56.0 | 137.9 | 2.46× | 3204 | 8532 | 62.4% |
| 30 | 29.3 | 74.6 | 2.55× | 73.7 | 200.4 | 2.72× | 4644 | 12852 | 63.9% |
| 40 | 37.5 | 99.3 | 2.65× | 96.7 | 268.9 | 2.78× | 6084 | 17172 | 64.6% |
| 50 | 44.9 | 124.2 | 2.77× | 125.3 | 339.8 | 2.71× | 7524 | 21492 | 65.0% |

![](bench/results/enc_vs_attributes.png)

Both schemes are **linear in n**. With 3 levels the asymptotic ratio approaches 3× (the baseline
stores the shared base attributes 3 times), and the measured ratio reaches 2.77× at n = 50.

### 3.3 Setup and KeyGen

Setup takes **0.44 ms** (two G1 exponentiations). KeyGen is linear: **5.2 ms for 5 attributes,
41.4 ms for 50** (≈0.8 ms per attribute: one hash-to-G2, two G2 exponentiations and one G1
exponentiation). A key is `96 + 144·|S|` bytes (7.3 KB for 50 attributes). Both are identical for
the two schemes, because the key format is BSW07's.

### 3.4 Extension vs re-encryption (Figure: `extension.png`)

| k existing levels | external extension | re-encrypt everything | speed-up | tighten the top gate (worst case) |
|---|---|---|---|---|
| 1 | 2.48 ms | 11.8 ms | 4.8× | 8.9 ms (10 leaves refreshed) |
| 5 | 2.43 | 20.9 | 8.6× | 18.1 (14 leaves, 4 DEKs re-wrapped) |
| 10 | **2.49** | 34.1 | **13.7×** | 30.7 (19 leaves, 9 DEKs re-wrapped) |

![](bench/results/extension.png)

* **External extension costs a constant ~2.5 ms** regardless of ciphertext size. It touches only
  the new branch, and `diff_ciphertexts` confirms **0 old components changed** (asserted in
  `tests/test_extend.py`).
* **Tightening** costs time proportional to the size of the tightened gate's subtree. The plot
  shows the *worst case* (tightening the root-most level, whose subtree is the whole tree), which
  is only slightly cheaper than re-encrypting. Tightening a lower gate is proportionally cheaper,
  and in **every** case the file bodies are not re-encrypted (only 32-byte DEKs are re-wrapped).
  For large files that is the dominant saving, which this 1 KiB benchmark does not show.

## 4. Security evaluation (test-suite summary)

`make test-all`: **88 passed**.

| Area | Tests | What is checked |
|------|-------|-----------------|
| Correctness | 51 | Parser (10 valid and 16 invalid policies), Shamir and Lagrange, hospital hierarchy for 10 attribute sets, thresholds, top-down hierarchy derivation, 100 random policy/attribute pairs vs the symbolic oracle, JSON round-trips, baseline equivalence |
| Extension | 14 | Byte-exact "unchanged" checks, repeated extension, AND-only rule (and a demonstration that OR *does* leak), attach, graft broaden/tighten, error cases, mismatched owner state |
| Security | 23 | Missing attribute, randomised ciphertexts, collusion of 2–3 users (any user's `D`), foreign authority, 10 tampering vectors, level swap, level rename, homomorphic re-randomisation attack, invalid curve points, structural mismatch, pure-Python backend |

## 4b. Comparison with the paper's own evaluation

| | Paper (Xiao et al. 2022) | This work |
|---|---|---|
| Implementation | Java, JPBC Type A curve, 160-bit group order, Intel i5 2.3 GHz | Python + Rust, BLS12-381, Ryzen 5 5500U |
| Workload | 300 KB PDF per file, 1000 runs per point | 1 KiB per file, 5 runs per point |
| 10 files, separated vs hierarchical encryption | about 23 s vs about 5 s (**about 4.6×**) | 135.5 ms vs 30.0 ms (**4.5×**) |
| External extension vs encrypting everything | "about 2 s faster" at 50 attributes | constant 2.5 ms vs 12–34 ms (4.8–13.7×) |
| Internal extension, Case 2 | cost rises with the number of updated attributes; equals full encryption when the whole tree is updated | same shape: refreshed leaves grow with the subtree, and tightening the top gate costs about as much as re-encrypting |
| KeyGen, Decrypt | linear in attributes (about 1.1 s to decrypt with 100 attributes) | linear (125 ms to decrypt with 50 attributes) |

The absolute times are not comparable (different curve, language and hardware). The **ratios and
shapes agree**, which is what supports the result. The paper compares its single-file scheme with
BSW07 only for KeyGen, Encrypt and Decrypt; the file-hierarchy comparison and the extension
comparison are against "separated encryption" and "encryption without extension", as here.

## 5. Threats to validity

* Python overhead: GT exponentiation is done in Python on top of the Rust group operation
  (~1.5 ms). Absolute numbers would be lower in C or Rust, but both schemes pay the same per
  operation, so the **ratios** are the meaningful result.
* The workload is a strict nested chain (best case for sharing). A hierarchy whose levels share
  few attributes gains less; with zero sharing, the two schemes are equal.
* Laptop CPU with frequency scaling: the standard deviations (in the CSVs) are mostly < 3%, with
  a few outliers in the baseline decrypt runs.

## 6. Resume-ready bullets (real numbers from this report)

* Implemented **EH-CP-ABE** (IEEE TIFS 2022) on BLS12-381 pairings in Python: hierarchical
  encryption of k related files under one access tree, with AES-256-GCM hybrid encryption and an
  88-test security suite (collusion, tampering, malleability, invalid-point attacks).
* Encrypting **10 hierarchical files in one ciphertext was 4.5× faster and 82.6% smaller** than
  per-file BSW07 CP-ABE, and decryption was **5.4× faster**.
* **Policy extension added a new access level in 2.5 ms without changing any existing ciphertext
  component** (13.7× faster than re-encrypting a 10-level record).
