# BAN logic proof (explained in simple words)

## What is BAN logic?

**BAN logic** is named after its inventors, Burrows, Abadi and Needham (1989/1990). It is a
**logic of beliefs**.

It does **not** search for attacks. Instead, it asks:

> "After the protocol finishes, is each device **right to believe** what it believes?"

For example: "Is the sensor right to believe that it shares a fresh secret key with the cluster
head, and with nobody else?"

We write down:
1. the **assumptions** (what each device knows or trusts at the start);
2. the **messages**, rewritten as the *claims* they carry;
3. a few **rules** (like rules in maths);

and then try to **derive** (prove) our goals step by step. If we can, the protocol gives the
right beliefs. If we get stuck, there is a security hole.

---

## 1. The symbols, and how to read them aloud

| Symbol | Read it as | Simple meaning |
|---|---|---|
| `P |≡ X` | "P **believes** X" | P is convinced X is true and acts on it |
| `P ◁ X` | "P **sees** X" | P received a message containing X and can read it |
| `P |~ X` | "P **once said** X" | P sent X at some time, maybe today, maybe last year |
| `P ⇒ X` | "P **is an authority on** X" | if P believes X, we should trust X (like trusting a passport office about passports) |
| `#(X)` | "X is **fresh**" | X was created during this run, so it is not an old copy |
| `P ↔K Q` | "K is a **shared secret** of P and Q" | only P and Q (and trusted parties) know K |
| `⟨X⟩_Y` | "X **protected by** secret Y" | a MAC of X made with secret Y; only someone who knows Y could make it |

**Example of reading a line aloud.** `SN |≡ CH |≡ R_CH` reads as "the sensor believes that the
cluster head believes R_CH is its value". In simple words: the sensor is sure the cluster head is
really present right now and is really using R_CH.

---

## 2. The rules we use

Think of these like the rules of algebra: if the things above the line are true, the thing after
the arrow is also true.

| Rule | Formal form | In simple words |
|---|---|---|
| **R1. Message-meaning** | `P |≡ Q ↔K P` and `P ◁ ⟨X⟩_K` ⟹ `P |≡ Q |~ X` | "If only Q and I know K, and I see X protected with K (and I didn't make it), then **Q said X** at some point." |
| **R2. Nonce-verification** | `P |≡ #(X)` and `P |≡ Q |~ X` ⟹ `P |≡ Q |≡ X` | "If Q said X, and X is fresh (new), then Q said it **just now**, so Q **currently** believes X." |
| **R3. Jurisdiction** | `P |≡ Q ⇒ X` and `P |≡ Q |≡ X` ⟹ `P |≡ X` | "If I trust Q as an authority on X, and Q believes X, then **I** believe X." |
| **R4. Freshness** | `P |≡ #(X)` ⟹ `P |≡ #(X, Y)` | "If one part of a message is fresh, the **whole message** is fresh." |
| **R5. Belief splitting** | `P |≡ Q |≡ (X, Y)` ⟹ `P |≡ Q |≡ X` | "If Q believes X and Y together, Q believes X." |
| **R6. Seeing splitting** | `P ◁ (X, Y)` ⟹ `P ◁ X` | "If I see X and Y together, I see X." |
| **DH. Diffie-Hellman rule** | P knows `r_P`, and `P |≡ Q |≡ R_Q` where `R_Q = r_Q·G` is fresh ⟹ `P |≡ P ↔SK Q` | "If I am sure R_Q really comes from Q right now, and I know my own random r_P, then the key built from them is a fresh secret between Q and me only." |

> **Note:** the original BAN logic has **no** Diffie-Hellman rule. The DH rule is a common
> extension, used in later logics such as SVO and GNY. It is safe because finding `r` from `r·G`
> is practically impossible on a real elliptic curve.

---

## 3. The messages, rewritten as claims ("idealisation")

**Idealisation** means removing the plain, unprotected parts of each message and keeping only
the protected claims.

```
M1   SN → BS (passed on by CH) : ⟨SN, CH, T1, R_SN⟩_RS_SN
M2   CH → BS                   : ⟨CH, T2, R_CH, M1⟩_RS_CH
M3a  BS → CH                   : ⟨BS, SN, R_SN, R_CH, T2, T3, "SN believes R_SN"⟩_RS_CH
M3b  BS → SN (inside M4)       : ⟨BS, CH, R_SN, R_CH, T1, T3, "CH believes R_CH"⟩_RS_SN
M4   CH → SN                   : ⟨CH, SN, T4, "SN and CH share SK"⟩_Kconf
M5   SN → CH                   : ⟨SN, CH, T4, "SN and CH share SK"⟩_Kconf
```

**In simple words:**
* M1: "I, the sensor, am here now, with this fresh value R_SN", protected by the sensor's secret.
* M2: the same from the cluster head, protected by the cluster head's secret.
* M3a: the base station tells the cluster head "the sensor is real and uses R_SN".
* M3b: the base station tells the sensor "the cluster head is real and uses R_CH".
* M4 and M5: each side says "I have the shared key", protected by that key.

---

## 4. The assumptions (what is true at the start)

| # | Assumption | In simple words | Why it is reasonable |
|---|---|---|---|
| A1 | `BS |≡ SN ↔RS_SN BS` | The base station believes RS_SN is a secret shared with the sensor | it created RS_SN itself |
| A2 | `SN |≡ SN ↔RS_SN BS` | The sensor believes the same | it got RS_SN in the factory over a safe cable |
| A3 | `BS |≡ CH ↔RS_CH BS` | Same for the cluster head's secret | same reason |
| A4 | `CH |≡ CH ↔RS_CH BS` | Same, seen by the cluster head | same reason |
| A5 | `BS |≡ #(T1)`, `BS |≡ #(T2)` | The base station believes T1 and T2 are fresh | the 2-second time limit plus the "already seen" memory |
| A6 | `SN |≡ #(T1)`, `SN |≡ #(r_SN)` | The sensor believes its own T1 and r_SN are fresh | it just created them |
| A7 | `CH |≡ #(T2)`, `CH |≡ #(r_CH)` | Same for the cluster head | it just created them |
| A8 | `SN |≡ BS ⇒ (CH |≡ R_CH)` | The sensor trusts the base station to vouch for cluster heads | the base station is the trusted centre |
| A9 | `CH |≡ BS ⇒ (SN |≡ R_SN)` | The cluster head trusts the base station to vouch for sensors | same |

---

## 5. The goals (what we want to prove)

| # | Goal | In simple words |
|---|---|---|
| G1 | `BS |≡ SN |≡ R_SN` | The base station is sure the real sensor is present now, using R_SN |
| G2 | `BS |≡ CH |≡ R_CH` | The base station is sure the real cluster head is present now, using R_CH |
| G3 | `CH |≡ SN |≡ R_SN` | The cluster head is sure about the sensor (through the base station) |
| G4 | `SN |≡ CH |≡ R_CH` | The sensor is sure about the cluster head (through the base station). Together with G3, this is **mutual authentication**. |
| G5 | `SN |≡ SN ↔SK CH` | The sensor believes SK is a fresh key shared with the cluster head only |
| G6 | `CH |≡ SN ↔SK CH` | The cluster head believes the same |
| G7 | `SN |≡ CH |≡ SN ↔SK CH` | The sensor is sure the cluster head really has SK (**key confirmation**) |
| G8 | `CH |≡ SN |≡ SN ↔SK CH` | The cluster head is sure the sensor really has SK (**key confirmation**) |

---

## 6. The proof, step by step

### Part A: the base station checks M1 and M2

| Step | Statement | How we got it | Simple meaning |
|---|---|---|---|
| 1 | `BS ◁ ⟨SN, CH, T1, R_SN⟩_RS_SN` | it received M1 | the base station sees M1 |
| 2 | `BS |≡ SN |~ (SN, CH, T1, R_SN)` | step 1 + A1 + rule R1 | only the sensor could have made this, so the sensor said it |
| 3 | `BS |≡ #(SN, CH, T1, R_SN)` | A5 + rule R4 | T1 is fresh, so the whole message is fresh |
| 4 | `BS |≡ SN |≡ (SN, CH, T1, R_SN)` | steps 2, 3 + rule R2 | the sensor said it just now |
| 5 | **`BS |≡ SN |≡ R_SN`** | step 4 + rule R5 | ✅ **Goal G1** |
| 6 | **`BS |≡ CH |≡ R_CH`** | the same steps for M2, using A3 and A5 | ✅ **Goal G2** |

### Part B: the cluster head checks M3a

| Step | Statement | How we got it | Simple meaning |
|---|---|---|---|
| 7 | `CH ◁ ⟨BS, SN, R_SN, R_CH, T2, T3, SN |≡ R_SN⟩_RS_CH` | it received M3 | the cluster head sees the base station's note |
| 8 | `CH |≡ BS |~ (…, SN |≡ R_SN)` | step 7 + A4 + rule R1 | only the base station could have made this note |
| 9 | `CH |≡ #(…)` | the note contains R_CH and T2, which the cluster head itself just made (A7), + rule R4 | so the note is fresh |
| 10 | `CH |≡ BS |≡ (SN |≡ R_SN)` | steps 8, 9 + rules R2, R5 | the base station believes it right now |
| 11 | **`CH |≡ SN |≡ R_SN`** | step 10 + A9 + rule R3 | ✅ **Goal G3** (the cluster head trusts the base station) |

### Part C: the sensor checks M3b (it arrives inside M4)

| Step | Statement | How we got it | Simple meaning |
|---|---|---|---|
| 12 | `SN ◁ ⟨BS, CH, R_SN, R_CH, T1, T3, CH |≡ R_CH⟩_RS_SN` | it received M4 | the sensor sees the base station's note |
| 13 | `SN |≡ BS |~ (…)` | step 12 + A2 + rule R1 | only the base station could have made it |
| 14 | `SN |≡ #(…)` | the note contains the sensor's own T1 and R_SN (A6), + rule R4 | so it is fresh, not an old note |
| 15 | `SN |≡ BS |≡ (CH |≡ R_CH)` | steps 13, 14 + rules R2, R5 | the base station believes it right now |
| 16 | **`SN |≡ CH |≡ R_CH`** | step 15 + A8 + rule R3 | ✅ **Goal G4**, so mutual authentication is proved |

### Part D: the session key

| Step | Statement | How we got it | Simple meaning |
|---|---|---|---|
| 17 | **`SN |≡ SN ↔SK CH`** | the sensor knows fresh r_SN (A6), has G4, + rule DH | ✅ **Goal G5** |
| 18 | **`CH |≡ SN ↔SK CH`** | the cluster head knows fresh r_CH (A7), has G3, + rule DH | ✅ **Goal G6** |

### Part E: key confirmation

| Step | Statement | How we got it | Simple meaning |
|---|---|---|---|
| 19 | `SN |≡ CH |~ (…)` | M4 is protected with Kconf (made from SK), + G5 + rule R1 | the cluster head made this proof |
| 20 | **`SN |≡ CH |≡ SN ↔SK CH`** | SK is fresh (because r_SN is fresh), + rules R4, R2, R5 | ✅ **Goal G7** |
| 21 | **`CH |≡ SN |≡ SN ↔SK CH`** | the same for M5 | ✅ **Goal G8** |

**All 8 goals are proved.** ∎

---

## 7. Why the same proof FAILS for the old protocol

Old messages, rewritten as claims:
* O1/O2: `⟨SN⟩_K_SN`, the token that never changes;
* O4: `{K_SC, CH}_K_SN`, the key locked with the sensor's long-term key.

| Device | What BAN gives | Where it gets stuck | What attack this means |
|---|---|---|---|
| Base station | Rule R1 works: "the sensor said this **at some time**" | Rule R2 **cannot** be used, because **nothing in the token is fresh**. The base station can never conclude "the sensor is here **now**". | **Replay attack** |
| Sensor | Rule R1 works: "the base station once sent this key" | Rule R2 **cannot** be used, because there is no fresh part. The sensor can't know the key is current. | **No mutual authentication, no session key** |
| Base station about the cluster head | **Nothing**: no message is protected with the cluster head's key | There is not even a first step. | **Impersonation** |

🧠 **The whole difference in one line:** in the old protocol, rule R2 (freshness) never applies.

---

## 8. What BAN logic CANNOT do (a common interview question)

1. **It doesn't check secrecy.** It can't show the attacker never learns SK. That's why we also
   use AVISPA and our attack-finder.
2. **The rewriting step (idealisation) is done by hand.** If you rewrite a message wrongly, you
   can "prove" a broken protocol secure. A famous paper by Nessett (1990) shows exactly this.
3. **It assumes perfect cryptography.** It ignores real-world problems like bit-flipping in
   AES-CTR, timing leaks, or invalid curve points.
4. **No Diffie-Hellman, forward secrecy or stolen-key reasoning without add-ons.** For example, the
   "stolen RS_SN" weakness (KCI) does not appear in BAN at all. Our attack-finder does find it:
   see `formal/dolev_yao/results.md`.
