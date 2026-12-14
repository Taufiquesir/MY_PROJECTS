# Test report: EH-CP-ABE compared with one BSW07 lock per file

## 1. How the tests were done

| Item | Value |
|---|---|
| Computer | AMD Ryzen 5 5500U laptop, Linux, Python 3.12.3 |
| Maths library | BLS12-381 curve, `py_arkworks_bls12381` (fast, written in Rust) |
| File locking | AES-256-GCM and HKDF-SHA256 |
| Repeats | Every point is the **average of 5 runs**. Error bars show the spread. |
| File size | 1 KiB per level. Small files let the scheme's own cost show clearly. |
| Comparison | BSW07 with the **same** library and the same file locking. One separate lock for each file. |
| Run it again | `make report` (about 30 seconds). Results go to `bench/results/`. |

**Test rule (a nested chain).** The lowest level needs 10 attributes joined by AND. Each higher level adds one more attribute:

```
@l1( @l2( @l3( a0 and ... and a9 ) and x2 ) and x1 )        (this is k = 3)
```

- This project keeps `10 + (k-1)` lock pieces.
- The normal method keeps `10k + k(k-1)/2` pieces, because each file repeats the lower rule.

## 2. Why the numbers look like this

Almost all the cost comes from the lock pieces for attributes. This project makes each piece **once**. The normal method makes the same piece again for every file. So the gap grows as the number of levels grows.

## 3. Results

### 3.1 Changing the number of levels (k)

| k | pieces (ours / BSW07) | Lock: ours | Lock: BSW07 | faster | Open: ours | Open: BSW07 | faster | Size: ours | Size: BSW07 | smaller |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 10 / 10 | 10.6 ms | 10.0 ms | 0.95x | 24.5 ms | 24.4 ms | 1.00x | 1548 B | 1548 B | 0.0% |
| 2 | 11 / 21 | 11.9 | 20.0 | 1.68x | 29.6 | 57.1 | 1.93x | 1800 | 3240 | 44.4% |
| 3 | 12 / 33 | 14.2 | 31.2 | 2.19x | 34.6 | 84.9 | 2.45x | 2052 | 5076 | 59.6% |
| 5 | 14 / 60 | 20.9 | 56.9 | 2.72x | 45.0 | 149.7 | 3.33x | 2556 | 9180 | 72.2% |
| 7 | 16 / 91 | 23.4 | 84.6 | 3.61x | 55.9 | 233.7 | 4.18x | 3060 | 13860 | 77.9% |
| 10 | 19 / 145 | **30.0** | 135.5 | **4.51x** | **73.9** | 401.8 | **5.43x** | **3816** | 21960 | **82.6%** |

![](bench/results/enc_vs_levels.png)
![](bench/results/dec_vs_levels.png)
![](bench/results/size_vs_levels.png)

What this shows:

- With **k = 1** both methods are the same. That is correct, because one level is just BSW07. The 0.95x is only noise.
- Our lock time grows **slowly**. The normal method grows **fast**, because each new file repeats the whole lower rule.
- Opening is even faster than locking (5.4x vs 4.5x). The user computes each shared piece **once** and reuses it for every level.

### 3.2 Changing the number of attributes (n), with 3 levels

| n | Lock: ours | Lock: BSW07 | faster | Open: ours | Open: BSW07 | faster | Size: ours | Size: BSW07 | smaller |
|---|---|---|---|---|---|---|---|---|---|
| 5 | 8.5 ms | 14.2 ms | 1.67x | 18.4 ms | 32.9 ms | 1.79x | 1044 B | 2052 B | 49.1% |
| 10 | 12.6 | 26.7 | 2.12x | 32.2 | 66.8 | 2.08x | 1764 | 4212 | 58.1% |
| 20 | 20.5 | 50.3 | 2.45x | 56.0 | 137.9 | 2.46x | 3204 | 8532 | 62.4% |
| 30 | 29.3 | 74.6 | 2.55x | 73.7 | 200.4 | 2.72x | 4644 | 12852 | 63.9% |
| 40 | 37.5 | 99.3 | 2.65x | 96.7 | 268.9 | 2.78x | 6084 | 17172 | 64.6% |
| 50 | 44.9 | 124.2 | 2.77x | 125.3 | 339.8 | 2.71x | 7524 | 21492 | 65.0% |

![](bench/results/enc_vs_attributes.png)

Both methods grow in a straight line with n. With 3 levels the best possible gain is about 3 times. We reach 2.77 times at n = 50.

### 3.3 Setup and KeyGen

- **Setup** takes **0.44 ms**.
- **KeyGen** grows in a straight line: **5.2 ms for 5 attributes, 41.4 ms for 50 attributes**.
- A key is `96 + 144 x (number of attributes)` bytes. With 50 attributes that is 7.3 KB.
- Both methods use the same keys, so these numbers are the same for both.

### 3.4 Adding a file later vs locking everything again

| k old levels | External extension | Lock everything again | faster | Make the top gate stricter (worst case) |
|---|---|---|---|---|
| 1 | 2.48 ms | 11.8 ms | 4.8x | 8.9 ms (10 pieces renewed) |
| 5 | 2.43 | 20.9 | 8.6x | 18.1 (14 pieces, 4 keys re-locked) |
| 10 | **2.49** | 34.1 | **13.7x** | 30.7 (19 pieces, 9 keys re-locked) |

![](bench/results/extension.png)

- **External extension always takes about 2.5 ms,** however big the old package is. It only builds the new part. `diff_ciphertexts` shows **0 old pieces changed**.
- **Making a gate stricter** costs time in proportion to the part of the tree under that gate. The graph shows the **worst case** (the top gate, so the whole tree). That is close to locking everything again. A gate lower in the tree costs less.
- In **every** case the file data is **not** locked again. Only 32-byte keys are re-locked. For big files this is the biggest saving. This test uses 1 KiB files, so it does not show it.

## 4. Safety tests

`make test-all` gives **108 passed**.

| Area | Tests | What is checked |
|---|---|---|
| Correct access | 51 | rule reader (10 good and 16 bad rules), secret splitting, hospital access for 10 attribute sets, thresholds, 100 random rules checked against a plain-logic model, save and load, same access as BSW07, refusal of risky rules |
| Extension | 14 | old data unchanged byte by byte, repeated extension, AND-only rule (and a test showing OR really leaks), attach, graft (broaden or tighten), refusal of risky changes, sealed owner state, error cases |
| Edge cases | 20 | same attribute in two leaves, duplicate and mixed-case attributes, reserved words, bad names and labels, a 5000-node rule refused, non-bytes file, stable choice among satisfied children, old copy keeps old access after tightening, user with no attributes, opening never changes the package |
| Safety | 23 | missing attribute, random output each time, 2 or 3 users joining keys, key from another authority, 10 ways of changing data, swapped or renamed levels, re-randomising attack, bad curve points, broken structure, the slow pure-Python backend |

## 4b. Compared with the paper's own tests

| | Paper | This project |
|---|---|---|
| Code | Java, JPBC library, 160-bit curve, Intel i5 | Python with Rust maths, BLS12-381, Ryzen 5 |
| File size and repeats | 300 KB file, 1000 runs | 1 KiB file, 5 runs |
| 10 files: separate vs together | about 23 s vs about 5 s (**about 4.6x**) | 135.5 ms vs 30.0 ms (**4.5x**) |
| External extension | "about 2 s faster" at 50 attributes | always 2.5 ms, 4.8 to 13.7 times faster |
| Internal extension, case 2 | cost grows with the number of renewed attributes | same shape |
| KeyGen and open | grow in a straight line (about 1.1 s to open with 100 attributes) | grow in a straight line (125 ms with 50 attributes) |

The times cannot be compared directly (different curve, language, and computer). The **ratios and shapes match.** That is the useful result.

## 5. Things that may limit these results

- Part of the maths runs in Python on top of Rust. The raw times would be lower in C or Rust. Both methods pay the same price, so the **ratios** still hold.
- The test rule is a straight chain. That is the best case for sharing. If levels share few attributes, the gain is smaller. With nothing shared, both methods are equal.
- The laptop speed changes a little. Most spreads are under 3%. A few BSW07 open runs had bigger spikes.

## 6. Resume lines (real numbers)

- Built **EH-CP-ABE** (IEEE TIFS 2022) in Python on BLS12-381. It locks k linked files in one package with AES-256-GCM. It has 108 tests for joined keys, changed data, re-randomising, and bad curve points.
- Locking **10 linked files in one package was 4.5x faster and 82.6% smaller** than one BSW07 lock per file. Opening was **5.4x faster**.
- **Adding a new access level took 2.5 ms and changed no old data.** That is 13.7 times faster than locking a 10-level record again.
