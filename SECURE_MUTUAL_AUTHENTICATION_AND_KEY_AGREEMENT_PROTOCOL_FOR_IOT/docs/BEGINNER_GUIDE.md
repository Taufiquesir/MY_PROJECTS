# The Beginner's Guide

### Secure Mutual Authentication & Key Agreement for IoT, explained from zero

**Who is this for?** Anyone. You do **not** need to know anything about security first.

**What will you get?** After reading, you should be able to:
* understand every word used in this project;
* understand every message the devices send, and **why** each part is there;
* know what happens in tricky situations ("edge cases");
* explain the whole project to a friend, a teacher or an interviewer.

**Signs used in this guide**
* 🧠 **Remember this**: an important idea.
* ⚠️ **Careful**: an edge case or a common mistake.
* 🗣️ **Say it like this**: a sentence you can say aloud in an interview.

---

## Contents

1. [The whole project on one page](#part-1--the-whole-project-on-one-page)
2. [The words you need](#part-2--the-words-you-need)
3. [The crypto tools, explained slowly](#part-3--the-crypto-tools-explained-slowly)
4. [The old protocol and how it breaks](#part-4--the-old-protocol-and-how-it-breaks)
5. [The new protocol, piece by piece](#part-5--the-new-protocol-piece-by-piece)
6. [Tricky situations (edge cases)](#part-6--tricky-situations-edge-cases)
7. [Proving security: BAN, AVISPA and our checker](#part-7--proving-security-ban-avispa-and-our-checker)
8. [Speed and size: what we measured](#part-8--speed-and-size-what-we-measured)
9. [How to explain it + interview answers](#part-9--how-to-explain-it--interview-answers)
10. [A tour of the code](#part-10--a-tour-of-the-code)
11. [Test yourself](#part-11--test-yourself)
12. [One-page summary](#part-12--one-page-summary)

---

# Part 1: The whole project on one page

### The setting

Imagine a **smart building**.

* There are hundreds of small **sensors**: temperature, smoke, door-open. They run on small
  batteries and have very weak processors.
* Each floor has a stronger box called the **cluster head**. It collects readings from the
  sensors on its floor.
* All cluster heads send data to one main computer, the **base station**. It connects the
  building to the cloud.

They all talk **by radio**. Radio is like **shouting in a big room**:
* everyone nearby can **hear** you;
* anyone can **shout a fake message** and pretend to be you.

### The four questions security must answer

| # | Question | Name |
|---|---|---|
| 1 | Sensor-1 says "I am Sensor-1". How do we know it is not lying? | **Authentication** |
| 2 | How does Sensor-1 know the cluster head is the real one? | **Mutual authentication** (both sides check) |
| 3 | How do the two get a secret that only they know, new for this talk? | **Key agreement** |
| 4 | How do we stop someone from recording a message and sending it again later? | **Freshness** (anti-replay) |

### What this project does

| Step | Simple words |
|---|---|
| **Break** | Build an older protocol (ICMDS style). Show 6 ways an attacker can beat it. |
| **Fix** | Build a better protocol (MAKA style), using elliptic-curve maths. |
| **Attack again** | Run the same 6 attacks. All of them fail now. |
| **Prove** | Check with logic and tools (BAN logic, AVISPA, our own checker). |
| **Measure** | Measure how much extra time and data the security costs. |

🗣️ *"I took an IoT login protocol that a 2019 paper showed was broken. I reproduced 6 attacks on
it, built a fixed ECC-based protocol that blocks all 6, proved it with formal methods, and
measured that it costs less than one millisecond per login."*

### A story to remember it

Think of an office building with a **security desk** (the base station), **floor wardens** (the
cluster heads) and **employees** (the sensors).

**The old way:**
* Employees show a **photocopied badge** that never changes. Anyone who once sees it can copy it.
* Floor wardens **show no badge at all**. Anyone can say "I am the warden".
* An employee accepts **any envelope** that says "your locker key", even an old one.

**The new way:**
* An employee writes a **dated, one-time note** that only they could write.
* The security desk checks it, and gives the warden and the employee each a **signed note about
  the other**: "this person is real".
* The warden and employee then create a **locker code together**, in a way that nobody watching
  can work out.
* Afterwards, they **destroy their scratch paper**, so nobody can rebuild the code later.

---

# Part 2: The words you need

Every word below has a **simple meaning**, an **example from this project**, and often a
⚠️ **common mistake**.

## 2.1 The basic goals of security

| Word | Simple meaning | In this project |
|---|---|---|
| **Confidentiality** | only the right people can **read** the data | readings are encrypted with AES-GCM |
| **Integrity** | nobody can **change** the data without being noticed | AES-GCM tag; MAC proofs on every message |
| **Availability** | the system keeps **working** for real users | protection against flooding (DoS) |
| **Authenticity** | you know **who made** a message | MAC made with a secret only the sender has |
| **Freshness** | the message is **new**, not an old copy | time in every message, "already seen" memory |
| **Non-repudiation** | the sender **can't deny** sending it later (needs signatures) | only the base station's "block device" notices |

⚠️ **Encrypted does not mean safe from changes.** The old protocol encrypts readings, so nobody can
read them, but an attacker can still **change** "temp=25" into "temp=95". See section 3.5.

## 2.2 Three words people mix up

| Word | Simple meaning | Example |
|---|---|---|
| **Identification** | **saying** who you are | "I am SN-1" (anyone can say this) |
| **Authentication** | **proving** who you are | "here is a proof only SN-1 could make" |
| **Authorization** | deciding what you are **allowed** to do | "SN-1 may join cluster CH-1" |

In our code, `ID_SN` is identification, `mac1` is authentication, and the "is it a sensor? is it
blocked?" checks are authorization.

## 2.3 Kinds of authentication

* **One-way authentication**: only one side proves itself. Example: when you log in to a website,
  you prove who you are to the website.
* **Mutual authentication**: **both** sides prove themselves to each other.
  🧠 IoT needs this. A **fake** gateway or cluster head could otherwise send wrong settings to
  sensors or steal their data.

**Two more ideas:**
* **Message authentication**: "this message was made by X".
* **Entity authentication**: "X is here **right now**".

A replayed (copied) message passes the first check (X really made it, once) but fails the second
(X is not here now). 🧠 That gap is exactly why replay attacks work.

## 2.4 Keys

A **key** is a secret number used to lock, unlock or sign data.

| Word | Simple meaning | Examples in this project |
|---|---|---|
| **Symmetric key** | the **same** key is used on both sides | `RS_i`, `K_enc`, `K_conf`, the old `K_i` |
| **Key pair** (asymmetric) | a **private key** (keep secret) + a **public key** (share freely) | `(d_i, Q_i)`, `(x_BS, P_BS)` |
| **Long-term key** | used for months or years | `RS_i`, `d_i`, `x_BS`, the old `K_i` |
| **One-time key** (ephemeral) | made for one login, then **destroyed** | `r_SN`, `r_CH` |
| **Session key** | protects one conversation | `SK` = `K_enc` + `K_conf` |
| **Master key** | the main key from which others are made | `x_BS` |
| **Pre-shared key** | put into the device in the factory | the old `K_i`; our `RS_i` |

### Sending a key vs. agreeing on a key

| Way | How it works | Problem |
|---|---|---|
| **Key transport** (old protocol) | one side **chooses** the key and sends it locked | if the lock's key is stolen later, **every** key ever sent can be unlocked |
| **Key agreement** (new protocol) | **both** sides add a part and **compute** the key; it never travels | none of that problem (this is Diffie-Hellman, section 3.9) |

### More key words

* **Key confirmation**: each side proves "I have the same key as you". Ours: `conf_CH`, `conf_SN`.
* **Key separation**: one key, one job. We make `K_enc` (only for encrypting) and `K_conf` (only
  for confirmation).
* **Key update / rotation**: replacing a key with a new one from time to time.
* **Epoch**: the **version number** of a key. Ours starts at 0 and goes up by 1 on each update.
* **Revocation**: officially **blocking** a device (lost, stolen or retired).

## 2.5 Tools for freshness

| Tool | What it is | How it helps |
|---|---|---|
| **Nonce** | a random number used **once** | if my reply contains your random number, I must have made it after you sent it |
| **Timestamp** | the **current time** inside the message | the receiver accepts it only if it is at most 2 seconds old (this 2 s is called the **window**, ΔT) |
| **Counter** (sequence number) | a number that goes up by 1 each message | the receiver accepts only bigger numbers than before |

**Comparing them:**

| | Nonce | Timestamp | Counter |
|---|---|---|---|
| Do clocks need to agree? | no | **yes, roughly** | no |
| Needs an extra message first? | **yes** (the random challenge) | no | no |
| What must the receiver remember? | its own random numbers | the messages from the last few seconds | the last number |
| Weak point | more messages | wrong clocks; copies sent **within** the window | forgetting the number after a restart |

🧠 We use **timestamps + an "already seen" memory**, and our one-time elliptic-curve values also
work like nonces.

## 2.6 Attacks

| Attack | What the attacker does | Old protocol | How the new one stops it |
|---|---|---|---|
| **Eavesdropping** | just listens | learns the fixed token | nothing useful to learn |
| **Replay** | sends a **copy** of a real old message | ✅ works | time + "already seen" memory + random values |
| **Impersonation** (spoofing) | writes a **new** message pretending to be someone | ✅ works | MAC proof needs the real secret |
| **Man-in-the-middle (MITM)** | sits between two devices, passes on and **changes** messages | ✅ works | everything is MAC-protected; AES-GCM |
| **Denial of Service (DoS)** | makes the service stop working by overloading it | ✅ works | cheap checks first; nothing stored for unproven requests |
| **Node capture** (stolen device) | steals a device and reads its memory | ✅ old data exposed | forward secrecy; revocation |
| **Key-compromise impersonation (KCI)** | uses A's **stolen** key to pretend to be **someone else** to A | n/a | ⚠️ **still possible**: a known limit |
| **Reflection** | sends your own message back to you | | every MAC has a label ("M1", "M4-CONF"…) |
| **Invalid-curve attack** | sends a fake "point" that is not on the curve, to leak secret bits | | every point is checked |
| **Timing attack** | measures **how long** a check takes, to guess secrets | | constant-time comparison |
| **Bit-flipping** | flips bits in encrypted data to change the hidden data | ✅ works on CTR | AES-GCM |

## 2.7 Properties of a good key exchange

* **Forward secrecy** (also called *perfect forward secrecy*, PFS): if keys are stolen **later**,
  **old** recorded conversations stay secret.
  🗣️ "Stealing my house key today does not open yesterday's safe."
* **Known-key security**: leaking one session key does not reveal other session keys.
* **Fresh key**: every login gets a new key.
* **Anonymity**: a listener can't tell **which** device is talking. ⚠️ This is **not** a goal
  here: IDs are sent openly.

## 2.8 Attacker models

* **Dolev-Yao model** (from 1983): the attacker **owns the network**. They can read, block,
  delay, reorder, copy and fake any message. But **cryptography is perfect**: no decrypting
  without the key, no reversing hashes, no faking MACs.
  🧠 AVISPA uses this model, and so does our `runner.py` (the "tap" sees every message).
* **Insider**: a real, registered device that behaves badly.
* **Computational model**: crypto is not perfect, only very hard to break. The bit-flipping attack
  only exists in this model.

---

# Part 3: The crypto tools, explained slowly

## 3.1 Hash function (SHA-256), written `H(x)`

A hash turns **any data** into a **32-byte fingerprint**.

| Property | Simple meaning | Why we need it |
|---|---|---|
| Same input → same output | always the same fingerprint | the base station can recompute `RS_i` |
| One-way | you **can't** get the data back from the fingerprint | the old token `H(ID + K)` does not reveal `K` |
| No collisions | you **can't** find two inputs with the same fingerprint | fingerprints are unique |
| Avalanche | change 1 bit of input → about half the output bits change | similar inputs give totally different fingerprints |

⚠️ **A hash is NOT proof of a secret.** Anyone can compute `H(message)`. To prove you know a
secret, you need a **MAC** (section 3.3).

## 3.2 Joining fields safely (why `encode()` exists)

Papers write `H(A‖B)`. The `‖` means "join A and B together".

**The problem:**
* A = "ab", B = "c" → joined: "abc"
* A = "a", B = "bc" → joined: "abc" ← **the same!**

An attacker could move letters from one field to another and the fingerprint would not change.

**Our fix:** [`encode()`](../src/iotauth/common/encoding.py) writes each field's **length** in front:
```
encode("ab", "c") = [2]ab[1]c
encode("a", "bc") = [1]a[2]bc      ← now different
```
Test: `test_encoding_is_unambiguous`.

⚠️ More edge cases handled by `encode()`:
* `True` is **rejected**. Python treats `True` as the number 1, which would silently give a wrong result.
* Negative numbers are rejected.
* Cut-off (truncated) data gives an error.

## 3.3 MAC (HMAC-SHA-256), written `MAC(k, x)`

A **MAC** (Message Authentication Code) is a **fingerprint that needs a secret key**.
* Only someone with key `k` can **make** it.
* Only someone with key `k` can **check** it.

So if `MAC(RS_SN, message)` is correct, the maker knows `RS_SN`, which means it is the sensor (or
the base station).

⚠️ **Why not just `H(key + message)`?** SHA-256 has a weakness called **length extension**. From
`H(key + message)` an attacker can compute `H(key + message + extra)` without knowing the key.
**HMAC** (RFC 2104) avoids this by hashing twice in a special way.

⚠️ **Constant-time comparison.** A normal `a == b` stops at the **first** wrong byte. A guess with
5 correct bytes therefore takes slightly longer than a guess with 0. By measuring time, an
attacker could guess a MAC **one byte at a time**. We use `hmac.compare_digest`, which always
takes the same time.

## 3.4 Encryption and AES

**Encryption** scrambles data so only the key holder can read it.

**AES** is the world-standard encryption method. It works on blocks of 16 bytes. To encrypt longer
data, it needs a **mode**. We look at two modes: CTR (old protocol) and GCM (new protocol).

## 3.5 AES-CTR mode (OLD protocol): why it is dangerous alone

CTR mode makes a long random-looking **keystream** from the key, then does:
`encrypted = data XOR keystream`.

(**XOR** is a simple bit operation: 0 XOR 0 = 0, 1 XOR 1 = 0, 0 XOR 1 = 1. Doing XOR with the same
value twice gives back the original.)

**The bit-flipping attack, step by step** (this is `attacks/mitm.py`):

```
Original reading :  t   e   m   p   =   2   5
As numbers (hex) :  74  65  6d  70  3d  32  35
Keystream        :  ??  ??  ??  ??  ??  k5  k6      ← attacker does NOT know these
Encrypted        :  ..  ..  ..  ..  ..  c5  c6      ← c5 = 0x32 XOR k5

The attacker guesses the 6th character is "2" (0x32) and wants "9" (0x39).
They change c5 into:  c5 XOR (0x32 XOR 0x39) = c5 XOR 0x0B
When the receiver decrypts:  (c5 XOR 0x0B) XOR k5 = 0x32 XOR 0x0B = 0x39 = "9"
```

The receiver reads **temp=95**, and **nothing tells it something is wrong**.

🧠 **Encryption without a tamper check lets attackers CHANGE data they cannot READ.**

## 3.6 AES-GCM mode (NEW protocol): encryption + tamper check

GCM is called **AEAD** (Authenticated Encryption with Associated Data). It gives you:
* **encryption** (nobody can read the data);
* a 16-byte **tag** (a tamper check).

Its parts:
* **Nonce** (12 bytes): a number that must **never repeat** with the same key.
  ⚠️ If it repeats, GCM breaks badly: attackers can learn data and fake tags.
  **Our fix:** nonce = direction (4 bytes) + counter (8 bytes). The counter only goes up, and the
  two directions (sensor→cluster head and back) use different prefixes, so a repeat is impossible.
* **AAD** (associated data): extra data that is **checked but not encrypted**. We put the IDs,
  direction and counter there, so an encrypted packet can't be moved to another conversation.
* **Tag**: checked **before** decrypting. If even one bit changed → error → we report `tampered-frame`.

## 3.7 Making keys: HKDF, written `KDF(secret, salt, info)`

After Diffie-Hellman, both sides share a raw secret value. It is secret, but not perfectly random,
and it is only one value. **HKDF** (RFC 5869) turns it into clean keys in two steps:

1. **Extract**: mix the raw secret with a **salt** into a strong random-looking value.
2. **Expand**: stretch it into as many key bytes as needed, using **info** as a label.

Our choices:
* `salt = H(T1, T3)`: makes each login's key unique.
* `info = "MAKA-SK" + ID_SN + ID_CH + R_SN + R_CH`: **ties** the key to these two devices and this
  login. A key for (SN-1, CH-1) can never equal a key for (SN-1, CH-2).
* We take 64 bytes: the first 32 are `K_enc` (encryption), the last 32 are `K_conf`
  (confirmation). One key, one job.

## 3.8 Elliptic-curve cryptography (ECC): the idea

An **elliptic curve** is a set of points `(x, y)` that satisfy an equation like
`y² = x³ + ax + b`, where all the maths is done **modulo p** ("clock arithmetic": numbers wrap
around after p).

You can **add** two points to get a third point. So you can also **multiply** a point by a number:
`3·G = G + G + G`.

**A tiny toy example** (checked by computer for this project): the curve `y² = x³ + 2x + 2`
(mod 17), with starting point `G = (5, 1)`:
```
1·G = (5, 1)     2·G = (6, 3)     3·G = (10, 6)     4·G = (3, 1)     ...
```

🧠 **The one-way trick:**
* Given `k` and `G`, computing `k·G` is **fast**.
* Given `G` and `k·G`, finding `k` is **practically impossible** on a real curve. This is called the
  **Elliptic Curve Discrete Logarithm Problem (ECDLP)**.

So:
* **private key** = a secret number `d`;
* **public key** = the point `Q = d·G`.

**P-256** (also called secp256r1) is a standard real curve. It gives about the same security as a
3072-bit RSA key, but with **much smaller keys**. That's why IoT likes ECC. One public point is 65
bytes long.

## 3.9 Diffie-Hellman with elliptic curves (ECDH)

How two devices agree on a secret **while everyone is listening**:

```
Sensor:  picks secret random r_SN, sends R_SN = r_SN·G
Cluster head: picks secret random r_CH, sends R_CH = r_CH·G

Sensor computes:       r_SN · R_CH = r_SN·r_CH·G
Cluster head computes: r_CH · R_SN = r_CH·r_SN·G      ← the SAME point!
```

**Toy check on the tiny curve:** sensor `r = 3` → sends `(10, 6)`. Cluster head `r = 7` → sends
`(0, 6)`. Then `3·(0, 6) = (6, 3)` and `7·(10, 6) = (6, 3)`. ✅ Same result.

**The same idea with ordinary numbers** (classic Diffie-Hellman, `p = 23`, `g = 5`):
* Alice picks 4 → sends `5⁴ mod 23 = 4`.
* Bob picks 3 → sends `5³ mod 23 = 10`.
* Alice: `10⁴ mod 23 = 18`. Bob: `4³ mod 23 = 18`. ✅ Both get 18.

A listener sees `R_SN` and `R_CH` but cannot compute the shared point. (This is the
**Computational Diffie-Hellman problem**, believed to be practically impossible.)

⚠️ **Plain Diffie-Hellman does not check WHO you are talking to.** An attacker in the middle can
swap in their own value and do Diffie-Hellman with both sides. That is why `R_SN` is inside
`mac1`, and `R_CH` is inside the base station's note `auth_SN`. Test: `attacks/mitm.py` →
rejected as `bad-mac1` and `bad-auth-sn`.

⚠️ **Always check that a received point is really on the curve.** If not, the maths happens on a
weaker curve and can leak bits of your private key (the **invalid-curve attack**). Our
`load_point()` rejects bad points. Tests: `test_ecdh_agrees_and_invalid_points_rejected`,
`test_invalid_curve_point_in_m4`.

🧠 **One-time values give forward secrecy.** If `r_SN` and `r_CH` are **deleted** right after use,
nobody can ever rebuild the shared point, even after stealing every long-term key. Our code
deletes them immediately (`self.pending = None` on the sensor, `del p.eph` on the cluster head).

## 3.10 Digital signatures (ECDSA)

A **signature** is made with a **private key** and checked with the matching **public key**.
* Anyone can **check** it.
* Only the private-key owner can **make** it.

We use signatures in two places:
1. The base station **signs "block this device" notices**. Cluster heads check them with `P_BS`.
   An attacker can't fake "please block CH-1".
2. A device **signs its key-update request** with its private key `d_i`. So a stolen `RS_i` alone
   can't change the device's identity.

---

# Part 4: The old protocol and how it breaks

Code: [`src/iotauth/old_scheme/entities.py`](../src/iotauth/old_scheme/entities.py)

## 4.1 Before the devices are installed (in the factory)

* The base station keeps a list: **device ID → that device's secret key K**.
* Each device keeps **only its own** key K.
* The base station has a **key pool** with 64 slots. Every join uses up one slot.

## 4.2 The messages

```
O1  Sensor → Cluster head : "JOIN", ID_SN, token = H(ID_SN + K_SN)
O2  Cluster head → Base   : ID_CH, ID_SN, token
O3  Base → Cluster head   : ID_SN, new key K_SC locked with K_CH, K_SC locked with K_SN
O4  Cluster head → Sensor : ID_CH, K_SC locked with K_SN
Data                      : ID_SN, reading encrypted with AES-CTR using K_SC
```

## 4.3 Why each line looks fine but is not

| Line | Looks fine because… | …but really |
|---|---|---|
| `token = H(ID_SN + K_SN)` | only the sensor knows `K_SN` | the token is **the same every time**. Record it once, reuse it forever. **(F1)** |
| O2 contains `ID_CH` | the base station knows which cluster head | nothing **proves** the sender is that cluster head **(F2)** |
| the base station uses a pool slot | it must store the key somewhere | anyone with a recorded token can **use up all the slots** **(F3)** |
| the sensor unlocks O4 | only the base station knows `K_SN` | an **old** O4 also unlocks fine, and the sensor can't tell **(F4)** |
| `K_SC` is locked with `K_SN` | it is encrypted | steal `K_SN` later and **every old K_SC** can be unlocked **(F5)** |
| data uses AES-CTR | it is encrypted | **bit-flipping** works (section 3.5) **(F6)** |

## 4.4 The six attacks, step by step

You can run all of them with `make attacks`, or one at a time:
`PYTHONPATH=src:. .venv/bin/python -m attacks.replay`

### Attack 1: Replay (`attacks/replay.py`)
1. The attacker listens while SN-1 joins, and **saves** message O1.
2. One hour later, the attacker sends that **same O1** to CH-1.
3. CH-1 passes it on. The base station checks the token: correct ✔. It makes a new key and answers.
4. **Result: SUCCESS.** The base station thinks SN-1 just joined again.
   Side effect: the real SN-1's key no longer matches.

### Attack 2: Impersonation (`attacks/impersonation.py`)
The attacker writes a **brand-new** message that was never sent: "SN-1 joins **CH-2**", using
SN-1's recorded token. The base station accepts it, because nothing links the token to a cluster
head, and CH-2 never proves who it is.

🧠 **Replay** = sending a **copy**. **Impersonation** = **making a new** fake message.

### Attack 3: Denial of Service (`attacks/dos.py`)
The attacker sends one recorded O2 **1000 times**. Every copy passes the token check and uses up
a pool slot. After 63 copies the pool is full. When a **real new sensor** (SN-NEW) tries to join,
it gets `bs-key-pool-exhausted`.

🧠 DoS does not need to break any crypto. It only needs the defender to **do work or store
something** for requests that are not proven.

### Attack 4: Man-in-the-middle / changing data (`attacks/mitm.py`)
The sensor sends "temp=25". The attacker flips 2 bytes of the encrypted data. The cluster head
decrypts "temp=95" (see section 3.5). Nothing warns it.

### Attack 5: Fake cluster head, no mutual authentication (`attacks/no_mutual_auth.py`)
SN-1 restarts and asks to join. The attacker **blocks** the real cluster head and answers with an
**old O4**. SN-1 accepts it, installs an old key, and believes it is in CH-1's cluster. SN-1
never checked **who** it was talking to.

### Attack 6: Reading old data after stealing a device (`attacks/forward_secrecy.py`)
1. The attacker records O4 and some encrypted readings.
2. Months later, they **steal** SN-1 and read `K_SN` from its memory.
3. They unlock the recorded O4 → get `K_SC` → decrypt **every** recorded reading.

---

# Part 5: The new protocol, piece by piece

Code: [`src/iotauth/enhanced_scheme/`](../src/iotauth/enhanced_scheme/)
All formulas are in one file: [`messages.py`](../src/iotauth/enhanced_scheme/messages.py)

## 5.1 Step 1: Initialization (`initialization.py`)

The base station chooses the **public settings**:
* the curve **P-256** and its starting point **G**;
* the hash **SHA-256**;
* the time limit **ΔT = 2000 ms** (2 seconds).

It also makes its **master key pair**: `x_BS` (secret) and `P_BS = x_BS·G` (public).

**The settings, and what happens if you choose them badly:**

| Setting | Our value | ⚠️ If too small | ⚠️ If too big |
|---|---|---|---|
| `window_ms` (time limit) | 2000 ms | real devices with slow links or slightly wrong clocks get rejected | old copies stay valid longer (the "already seen" memory still catches them, but needs more space) |
| `max_pending_per_ch` (unfinished logins a cluster head keeps) | 256 | real bursts of logins get refused | an attacker can fill the cluster head's memory |
| `session_max_messages` | 1,000,000 | frequent re-logins | one key used for too long |
| `session_lifetime_ms` | 24 hours | frequent re-logins | one key used for too long |

## 5.2 Step 2: Key generation (`key_generation.py`)

Each device makes its **long-term key pair** `(d_i, Q_i = d_i·G)`. For every login, it later also
makes a **one-time pair** `(r, R = r·G)`.

## 5.3 Step 3: Registration (`registration.py`)

This happens **once**, in the factory, over a **safe cable** (not by radio):
```
device → base station : my ID, my role, my public key Q_i
base station          : RS_i = H("MAKA-RS", ID_BS, x_BS, ID_i, role_i, Q_i, epoch_i)
base station → device : RS_i, epoch, ID_BS, P_BS
```

**Why each part is inside RS_i:**

| Part | Why |
|---|---|
| `"MAKA-RS"` | a **label**, so this hash can never be confused with any other hash in the system |
| `x_BS` | only the base station can compute RS. It does not even need to **store** RS, so a stolen database reveals no secrets. |
| `ID_i` | every device gets a different RS |
| `role_i` | a sensor's RS can never work as a cluster head's RS (test: `test_sensor_cannot_act_as_cluster_head`) |
| `Q_i` | ties the secret to the device's public key |
| `epoch_i` | the version number. When it changes (key update), the old RS stops working. |

⚠️ **Registration edge cases:** registering the same ID twice → error; a broken public key →
rejected; an unknown role (for example "ADMIN") → rejected.

## 5.4 Step 4: Authentication, message by message

### M1: Sensor → Cluster head
`ID_SN, ID_CH, T1, R_SN, mac1`

| Part | Why it is there | What breaks without it |
|---|---|---|
| `ID_SN` | says who is asking | the base station can't find the sensor's RS |
| `ID_CH` (also inside mac1) | says which cluster head the sensor wants | an attacker could pass the sensor's request through **their own** cluster head |
| `T1` | the time, for freshness | the message could be replayed forever |
| `R_SN = r_SN·G` | the sensor's half of Diffie-Hellman, and also a random nonce | no session key, no forward secrecy |
| `mac1 = MAC(RS_SN, "M1", ID_SN, ID_CH, T1, R_SN)` | proof that the sender knows RS_SN, made **now**, with **this** T1 and R_SN | anyone could pretend to be the sensor, or swap R_SN |

**What the cluster head checks.** It does not know RS_SN, so it **can't** check mac1. It checks:
1. Is `ID_CH` me? If not → `not-for-me`
2. Is this sensor blocked? → `revoked`
3. Is `T1` recent? → `stale-timestamp`
4. Have I seen this exact message before? → `replayed-m1`
5. Do I have room for another unfinished login? → `too-many-pending`

Then it makes its own one-time value `r_CH`, remembers this unfinished login under a unique
**handle** `H("SID", ID_SN, mac1)`, and builds M2.

### M2: Cluster head → Base station
`ID_CH, T2, R_CH, M1, mac2 = MAC(RS_CH, "M2", ID_CH, T2, R_CH, ID_SN, T1, R_SN, mac1)`

mac2 proves the cluster head is real, and **ties** its value R_CH to **this exact** sensor request.

### What the base station checks, and why the ORDER matters

| # | Check | Cost | Stops |
|---|---|---|---|
| 1 | read every field, checking its type | tiny | broken messages |
| 2 | is `T2` recent? | tiny | old copies |
| 3 | is the cluster head registered, really a cluster head, and not blocked? does M1 name this cluster head? | a quick table look-up | unknown, blocked or wrong-role devices |
| 4 | is `mac2` correct? | 1 hash + 1 MAC (a few microseconds) | fake cluster heads |
| 5 | is `T1` recent? is the sensor active? is `mac1` correct? | 1 hash + 1 MAC | fake sensors |
| 6 | have I seen M1 or M2 before? | a quick look-up | copies sent within the 2 seconds |
| 7 | are `R_SN` and `R_CH` valid points on the curve? | **elliptic-curve maths (expensive)** | invalid points |

🧠 **Cheap checks first, expensive checks last, store things last.** A fake request is thrown away
at step 4, for about 11% of the cost of a real one, and **nothing is stored**.

⚠️ The "already seen" memory is updated **only after** the MAC checks pass. Otherwise, an attacker
could fill it with junk, or plant a fingerprint to block a real message.

### M3: Base station → Cluster head
`ID_SN, ID_CH, T3, sid, auth_CH, auth_SN`

* `auth_CH = MAC(RS_CH, "M3-CH", ID_BS, ID_CH, ID_SN, R_SN, R_CH, T2, T3)`
  → *"Dear cluster head: I checked the sensor. R_SN really is its value. This answers YOUR request
  (your R_CH, your T2)."*
* `auth_SN = MAC(RS_SN, "M3-SN", ID_BS, ID_SN, ID_CH, R_SN, R_CH, T1, T3)`
  → *"Dear sensor: the cluster head is real. R_CH really is its value. This answers YOUR request
  (your R_SN, your T1)."*
* `sid` tells the cluster head which unfinished login this answer is for.

### M4: Cluster head → Sensor
`ID_CH, ID_SN, R_CH, T3, auth_SN, T4, conf_CH`

Before sending M4, the cluster head has:
1. checked `auth_CH`;
2. computed the shared point `Z = r_CH · R_SN`;
3. made the keys;
4. **deleted** `r_CH`.

`conf_CH = MAC(K_conf, "M4-CONF", ID_CH, ID_SN, T4)` proves "I have the key".

**What the sensor checks, in order:**
1. Am I waiting for an answer? (Otherwise → `no-pending-request`)
2. Is it from the cluster head I asked? (`unexpected-ch`)
3. Are `T3` and `T4` recent? (`stale-timestamp`)
4. Is `auth_SN` correct? This proves the cluster head and R_CH are real, **and** that the answer
   is new, because it contains the sensor's own fresh `R_SN` and `T1`. (`bad-auth-sn`)
5. Compute `Z = r_SN · R_CH`. This also checks that R_CH is a valid point.
6. Make the keys and check `conf_CH` (`bad-conf-ch`).
7. **Delete** `r_SN`, and open the secure data channel.

### M5: Sensor → Cluster head
`ID_SN, ID_CH, T4, conf_SN`, where `conf_SN = MAC(K_conf, "M5-CONF", ID_SN, ID_CH, T4)`. This proves
"I have the key too". Only now does the cluster head mark the login as **finished**.

## 5.5 Step 5: The session key (`session_key.py`)

```
Z = r_SN · R_CH = r_CH · R_SN                     (both get the same point)
K_enc + K_conf = HKDF(Z, salt = H(T1, T3), info = "MAKA-SK" + ID_SN + ID_CH + R_SN + R_CH)
```

## 5.6 Sending sensor readings safely (`secure_channel.py`)

Each data packet holds: the sensor ID, the direction, a counter (`seq`) and the encrypted data.

* `seq` starts at 1 and goes up by 1 for every packet.
* The receiver accepts only a `seq` **bigger** than the last one. This blocks copies and
  out-of-order old packets.
* ⚠️ The receiver updates its "last seq" only **after** the tamper check passes. Otherwise, a
  fake packet with a huge `seq` could block all real packets.
* The nonce must equal "direction + seq". This is checked before decrypting.
* After 1,000,000 packets or 24 hours, sending stops with `session-expired`, and the devices must
  log in again (this is called **re-keying**).

## 5.7 Blocking a device and changing secrets (`maintenance.py`)

### Blocking (revocation)
```
base station → all cluster heads : device ID, time T, signature by x_BS
cluster head : check the signature with P_BS, check T is recent
               → add the device to the block list, end its session, drop unfinished logins
```
Even a cluster head that **missed** the notice is safe, because the base station itself refuses
blocked devices in M2.

### Changing a device's secret (key update)
```
device → base station : ID, epoch, new public key Q_new, time T,
                        signature with the OLD private key d_old,
                        MAC with the OLD secret RS_old
base station : T recent? epoch matches? (otherwise it's an old copy) MAC OK? signature OK?
               → epoch + 1, save Q_new, make RS_new
base station → device : the new epoch, and RS_new locked with a key made from RS_old
```
🧠 An attacker needs **both** `d_old` **and** `RS_old` to take over a device. One stolen secret is
not enough.

## 5.8 How each new feature fixes an old weakness

| Old weakness | New fix |
|---|---|
| F1: token never changes | time T1 + "already seen" memory + fresh R_SN inside mac1 |
| F2: cluster head proves nothing | mac2 made with RS_CH |
| F3: storing things for anyone | checks in a smart order; store only after the MACs pass; memory has limits |
| F4: sensor checks nothing | auth_SN covers the sensor's own fresh values; plus conf_CH |
| F5: key is sent, not agreed | one-time ECDH; one-time values deleted |
| F6: no tamper check on data | AES-GCM + counter |

---

# Part 6: Tricky situations (edge cases)

For each situation: **what happens**, **where in the code**, and **which test proves it**.

| # | Situation | What happens | Where in code | Test |
|---|---|---|---|---|
| 1 | Normal login | login works; both sides have the same key | `runner.enhanced_handshake` | `test_correct_login_establishes_matching_keys` |
| 2 | Wrong secret RS (like a wrong password) | rejected: `bad-mac1` | base station, check 5 | `test_wrong_secret_is_rejected` |
| 3 | Device that was never registered | rejected: `unknown-node` | `_active()` | `test_unregistered_device_is_rejected` |
| 4 | Sensor pretends to be a cluster head | rejected: `wrong-role` | `_active()` | `test_sensor_cannot_act_as_cluster_head` |
| 5 | Message older than 2 seconds | rejected: `stale-timestamp` | `_require_fresh` | `test_expired_timestamp` |
| 6 | Time **in the future** | rejected (the limit works in both directions) | `is_fresh` | `test_future_timestamp` |
| 7 | 1.5 seconds of normal delay | **accepted** (inside the limit) | — | `test_clock_skew_inside_window_is_tolerated` |
| 8 | Copy sent within 2 seconds | rejected: `replayed-m1` / `replayed-m2` | "already seen" memory | `test_replayed_message_within_window` |
| 9 | Old M4 with times changed to "now" | rejected: `bad-auth-sn` | the sensor checks its own T1 and R_SN | `test_old_m4_not_accepted_in_new_session` |
| 10 | Any field of M1–M5 changed | rejected (12 cases tested) | MAC checks | `test_tampered_field_breaks_handshake` |
| 11 | Encrypted data changed | rejected: `tampered-frame` | AES-GCM | `test_tampered_data_frame` |
| 12 | Data packet copied, or an old one sent late | rejected: `replayed-frame` | counter | `test_replayed_data_frame` |
| 13 | Counter changed by the attacker | rejected: `bad-nonce` | nonce must match the counter | `test_frame_seq_tamper_without_key_fails` |
| 14 | Missing field, wrong type, `True` used as a number | rejected: `ValueError` | `wire.field` | `test_malformed_m1` |
| 15 | Point not on the curve | rejected | `load_point` | `test_invalid_curve_point_in_m4` |
| 16 | M1 sent to the wrong cluster head | rejected: `not-for-me` | cluster head | `test_m1_for_other_cluster_head_refused` |
| 17 | Real M1 passed through a different cluster head | rejected: `bad-mac1` (ID_CH is inside mac1) | base station | `attacks/impersonation.py` |
| 18 | M3 arrives but no login is waiting | rejected: `no-pending-session` | cluster head | `test_m3_without_pending_session` |
| 19 | Fake M1 sent while a real login is running | the real login still finishes | unique handle `H(ID, mac1)` | `test_forged_m1_does_not_clobber_genuine_handshake` |
| 20 | Flood of unfinished logins | `too-many-pending`; old ones expire after 4 s | cluster head | `test_pending_cap` |
| 21 | "Already seen" memory is full | refuse new messages (never forget old ones early) | `ReplayCache` | `test_replay_cache_overflow_refuses` |
| 22 | Too many packets in one session | `session-expired` → log in again | secure channel | `test_session_expiry_forces_rekey` |
| 23 | Blocked sensor | session ended; new logins refused | maintenance | `test_revoked_sensor_cannot_authenticate` |
| 24 | Fake or old "block" notice | rejected: `bad-signature` / `stale-timestamp` | maintenance | `test_forged_revocation_notice_rejected`, `test_stale_revocation_notice_rejected` |
| 25 | Using the old RS after a key update | rejected: `bad-mac1` | epoch inside RS | `test_old_secret_useless_after_update` |
| 26 | Key-update request copied | rejected: `wrong-epoch` | maintenance | `test_key_update_replay_rejected` |
| 27 | Key update with a stolen RS but no private key | rejected: `bad-signature` | maintenance | `test_key_update_needs_private_key` |
| 28 | Same ID registered twice / broken key / unknown role | error | `register` | `test_registration_rejects_duplicates_and_bad_keys` |
| 29 | "ab"+"c" vs "a"+"bc" | different bytes | `encode` | `test_encoding_is_unambiguous` |
| 30 | Huge network packet (over 64 KB) | rejected before using memory | `net.recv` | network demo |
| 31 | Unknown message type at the cluster head | replies `ERROR`, keeps running | `cluster_head.handle` | network demo |
| 32 | Device stolen **after** a login | old data stays secret | one-time values deleted | `attacks/forward_secrecy.py` |
| 33 | Sensor's RS stolen **before** a login | ⚠️ the attacker can pose as the cluster head to **that** sensor (KCI) | known limit | `formal/dolev_yao` (KCI row) |

### Things we deliberately do NOT solve (and why)

* **Clock more than 2 seconds wrong:** the device is locked out until its clock is fixed (for
  example, by a time message from the base station). This is the price of using timestamps.
  Nonces would need an extra message.
* **Privacy:** device IDs are sent openly, so a listener can see **which** sensor talks (but not
  **what** it says). A fix would be changing fake names (pseudonyms) every session.
* **Radio jamming or noise floods:** no protocol can stop these.
* **A base station hacked during a session:** the base station is the root of trust. If it is
  hacked, everything is.

---

# Part 7: Proving security: BAN, AVISPA and our checker

## 7.1 Why tests are not enough

**Tests** only check the attacks **you thought of**.

**Formal verification** uses logic and maths to check **every possible attack inside a model**:
an attacker who mixes messages from different logins, in any order, playing any role. Many
protocols that passed testing were later broken by such tools.

## 7.2 Two ways to model cryptography

| Model | Simple idea | Who uses it |
|---|---|---|
| **Symbolic** (Dolev-Yao) | Messages are symbols like `h(RS, T1)`. Crypto is a perfect black box. Computers can search every possibility. | AVISPA, ProVerif, Tamarin, our checker |
| **Computational** | Messages are real bits. The attacker is a program that guesses with some probability. Proofs are done by hand. | research papers |

The AES-CTR bit-flipping attack only exists in the **computational** model. That's why we show it
with real code, not with the symbolic checker.

## 7.3 BAN logic in 5 minutes

BAN logic asks: **"After the login, is each device right to believe what it believes?"**
Full proof: [`formal/ban_logic_proof.md`](../formal/ban_logic_proof.md).

**How to read one line:** `SN |≡ CH |≡ R_CH` means "the sensor believes that the cluster head
believes R_CH is its value". In plain words: the sensor is **sure the cluster head is here now**,
using R_CH.

**The two rules that do most of the work:**
1. **Message-meaning rule:** "If only Q and I share secret K, and I see a message protected with
   K that I didn't make, then **Q said it** (at some time)."
2. **Nonce-verification (freshness) rule:** "If Q said it, and it contains something **fresh**,
   then Q said it **just now**."

🧠 **The whole old-vs-new difference, in BAN terms:** in the old protocol, rule 1 works, but rule
2 **never** works, because nothing is fresh. So the base station can only conclude "the sensor
said this **once**, maybe last year". That is exactly a replay attack.

**A tiny example you can draw on a whiteboard:**
```
Message: SN → BS : ⟨T1, R_SN⟩ protected with RS
Assumptions: BS believes RS is shared with SN;  BS believes T1 is fresh

1. BS sees the protected message
2. rule 1 (message-meaning)     → BS believes SN once said (T1, R_SN)
3. T1 is fresh                   → BS believes (T1, R_SN) is fresh
4. rule 2 (nonce-verification)  → BS believes SN believes (T1, R_SN) now
5. take out R_SN                 → BS believes SN believes R_SN        ✔ goal reached
```

**What BAN logic cannot do** (a common interview question):
* it doesn't check **secrecy**;
* the rewriting step ("idealisation") is done **by hand** and can hide mistakes;
* it assumes **perfect crypto**;
* it has no built-in Diffie-Hellman or stolen-key reasoning.

## 7.4 AVISPA and HLPSL

**AVISPA** is a free tool that **automatically searches for attacks**. You describe the protocol in
a language called **HLPSL**. AVISPA then plays the attacker and tries everything.

It has two main search engines:
* **OFMC** (On-the-Fly Model Checker): builds the tree of attacker moves step by step. Fast at
  finding attacks.
* **CL-AtSe** (Constraint-Logic-based Attack Searcher): turns the protocol into equations and
  solves them. Good with XOR and exponent maths.

**SPAN** is the window program for AVISPA, usually used as a ready-made virtual machine.

⚠️ AVISPA checks only the **number of sessions you list**. "SAFE" means "no attack in those
sessions", not "safe forever".

**Reading our `enhanced.hlpsl` (a short walk-through):**

```
role sensor (SN, CH, BS : agent, RSsn : symmetric_key, H : hash_func, G : text, SND, RCV : channel(dy))
```
→ "This is the sensor's program. It knows these names, its secret RSsn, a hash function H and the
point G. `channel(dy)` means the attacker controls the network."

```
1. State = 0 /\ RCV(start) =|>
   State' := 2 /\ T1' := new() /\ Rsn' := new()
   /\ SND(SN.CH.T1'.exp(G,Rsn').H(RSsn.m1.SN.CH.T1'.exp(G,Rsn')))
```
→ "When I am in state 0 and get the start signal: move to state 2, make a fresh T1 and a random
Rsn, and send M1." A dash (`T1'`) means a **new** value. `exp(G, Rsn')` means `Rsn·G`. A dot `.`
means "joined together".

```
   /\ witness(SN, BS, bs_sn_xsn, exp(G,Rsn'))
```
→ "I want the base station to be sure about this value." The base station has the matching line
`request(BS, SN, bs_sn_xsn, Xsn')`, meaning "I am now sure the sensor sent this". If a request
happens **without** a matching witness, or **twice** for one witness (that is, a replay), AVISPA
reports an attack.

```
   /\ secret(SK', sk, {SN, CH})
```
→ "Only the sensor and the cluster head may ever know SK."

```
composition session(sn,ch,bs,...) /\ session(sn,ch,bs,...) /\ session(i,ch,bs,...) /\ session(sn,i,bs,...)
```
→ The test scenario: **two normal logins** (to catch replays), one where **the attacker `i` is a
registered sensor**, and one where **the attacker is a registered cluster head**.

**Expected results:** `old.hlpsl` gives **UNSAFE** (the attacker re-sends the old token);
`enhanced.hlpsl` gives **SAFE**.
⚠️ **Not run yet.** See [`formal/avispa/README.md`](../formal/avispa/README.md) for step-by-step instructions.

## 7.5 Our own attack-finder (runs on any computer)

[`formal/dolev_yao/checker.py`](../formal/dolev_yao/checker.py) is a small (~100 lines) version of
what the big tools do.

**How messages are written:**
* `"a"`: a simple value (a name, key or time);
* `cat(...)`: several values joined;
* `h(...)`: a hash or MAC;
* `senc(k, m)`: m locked with key k;
* `dh(x, y)`: the elliptic-curve point `x·y·G`.

**What the attacker can do:**
1. **Take apart:** split joined values; unlock `senc(k, m)` **if** they can build `k`.
2. **Build:** they can build something if they already know it; or if it is a join, hash or lock
   and they can build every piece; or if it is `dh(...)` and they know a point plus the missing
   secret numbers.

**How a goal is checked:** the attacker records one full login. A new login starts. Can the
attacker **build** a message that a device would accept?

| Check | Result | Why |
|---|---|---|
| Old: re-send the token to the base station | **ATTACK** | the exact token is in the recording |
| New: build `mac1` for the new T1 | **SAFE** | it needs `RS_SN`, which the attacker doesn't have |
| New: build the old session key, after stealing **all** long-term keys | **SAFE** | it needs `r_SN` or `r_CH`, which were deleted |
| New: with `RS_SN` stolen, build the base station's note to the sensor | **ATTACK** | this is the known KCI limit (next section) |

## 7.6 The known weakness: key-compromise impersonation (KCI)

**What it is:** if an attacker **steals Sensor-1's secret RS_SN** (for example, by reading its
memory), they can compute the base station's note `auth_SN` themselves. They can then **pretend
to be a real cluster head to Sensor-1**, and agree a key with it.

**What the attacker still can NOT do:**
* read **other** sensors' data;
* read Sensor-1's **old** data (forward secrecy still protects it).

**How we reduce the risk:** revocation (block the device), key update (change RS), and short
sessions.

**A full fix (future work):** the cluster head proves itself to the sensor with a **digital
signature** made with its own private key, checked against a certificate signed by the base
station. Then stealing the sensor's secret would not help. The cost is one extra signature check
on the sensor (about 1 ms).

---

# Part 8: Speed and size: what we measured

Results: [`bench/results/results.md`](../bench/results/results.md). Run `make bench` to measure again.

## 8.1 The words

| Word | Simple meaning |
|---|---|
| **Computation cost** | how much CPU time each device spends per login |
| **Communication cost** | how many bytes are sent per login. On radio, bytes cost battery. |
| **µs** (microsecond) | one millionth of a second. 1000 µs = 1 ms. |
| **Median** | the middle value of all runs. Rare slow runs don't affect it, so it is better than the average. |
| **p95** | 95% of runs were faster than this. It shows the slow cases. |
| `T_h`, `T_mac`, `T_ecm` | the time for one hash, one MAC, or one elliptic-curve multiplication. Papers count these, for example "the sensor does 2 T_ecm + 5 T_h". |

## 8.2 What the sensor does in one login

* 2 elliptic-curve operations: making `R_SN`, and computing the shared point `Z`;
* about 5 MACs and 2 hashes;
* 1 HKDF.

The elliptic-curve operations take most of the time. In total, the sensor spends between **0.34
and 0.67 ms** per login on a laptop (the number changes with how busy the computer is).

## 8.3 How to talk about the numbers

* "Security costs about **13×** the CPU time of the broken protocol. But that is still under 1 ms,
  and it is paid **once per login**, not once per reading."
* "On a real tiny sensor chip, elliptic-curve maths is much slower (tens to hundreds of
  milliseconds without special hardware). So a login can take a big part of a second there. That
  is fine once per session. Measure on the real board."
* "A fake request costs the base station only about **11%** of a real one, and nothing is stored.
  That is why flooding doesn't work."
* ⚠️ These are **our** numbers, on a laptop, in Python. They are **not** the paper's numbers.

---

# Part 9: How to explain it + interview answers

## 9.1 In 30 seconds

"IoT sensors must prove who they are and agree on secret keys over open radio. A 2019 paper showed
that an older protocol, ICMDS, could be beaten by replay, impersonation and denial-of-service
attacks. I reproduced six attacks against it in Python, built an ECC-based protocol with mutual
authentication that blocks all six, checked it with BAN logic, AVISPA models and my own
symbolic attack-finder, and measured that it costs less than a millisecond per login."

## 9.2 In 2 minutes, at a whiteboard

Draw three boxes: **Sensor — Cluster head — Base station**. Then say:
1. "The old protocol sends a token that **never changes**. Record it once, and you are that sensor forever."
2. Draw M1 to M5. "The new protocol adds a **time** and a **random value** to every message, and a
   **MAC proof** made with a secret only that device and the base station share."
3. "The base station tells each side 'the other one is real'. That's **mutual authentication**."
4. "The sensor and cluster head do **Diffie-Hellman** with one-time values. The key never travels,
   and the one-time values are deleted. That's **forward secrecy**."
5. "**Cheap checks first**, so fake requests are thrown away early. That's **DoS protection**."

## 9.3 For someone non-technical

"The old system used a reusable paper ticket: anyone who photographs it can get in. The new system
uses a ticket printed with the current time and a random number, signed by you, which the gate
checks with the box office. The box office then gives you and the gate matching halves of a
one-time code, which you both throw away afterwards."

## 9.4 The 7 interview questions from the project plan

**Q1. What is mutual authentication, and why is one-way not enough?**
Both sides prove who they are to each other. With one-way authentication, only the device proves
itself. A **fake gateway** could then accept the device's login and send it bad settings or
firmware, or collect its data. In our old protocol, the sensor accepted any key message, so an
attacker could push an old key onto it (`attacks/no_mutual_auth.py`).

**Q2. How do nonces and timestamps stop replay? What are the trade-offs?**
Both make every message unique to its moment.
* A **nonce** needs an extra message (the challenge) but no clocks.
* A **timestamp** needs roughly synchronised clocks, but no extra message. It still allows a copy
  sent **within** the time limit, so you also need an "already seen" memory.

We use timestamps + memory, and our one-time elliptic-curve values act like nonces.

**Q3. What is forward secrecy?**
If long-term keys are stolen later, old conversations stay secret. You get it by using
**one-time** Diffie-Hellman values and deleting them after use. In our demo, even with **every**
long-term key stolen (including the base station's master key), old recorded data could not be
decrypted. TLS 1.3 made this mandatory for the same reason.

**Q4. What does BAN logic prove, and what are its limits?**
It proves that, given the starting assumptions, each device is **right to believe** things like
"I share a fresh key with the cluster head" or "the cluster head is here now". Limits: it does
not check secrecy; the rewriting step is done by hand and can hide mistakes (Nessett's critique);
it assumes perfect crypto; it has no built-in Diffie-Hellman or stolen-key reasoning. That's why
we also use tools like AVISPA.

**Q5. What is the Dolev-Yao attacker model?**
The attacker **controls the network**: they can read, block, change, copy and fake messages, and
can even be a registered insider. But they **cannot break** the crypto itself. It's the standard
model for designing protocols, and it is what AVISPA, ProVerif and Tamarin assume.

**Q6. How does AVISPA find attacks? What is the difference between OFMC and CL-AtSe?**
You describe the roles, what the attacker knows, and which logins happen, in HLPSL. The tool
explores every order of attacker actions over those logins, and checks the goals (secrecy and
authentication). **OFMC** builds the search tree lazily and on the fly, so it is fast at finding
attacks. **CL-AtSe** turns traces into equations and simplifies them, so it is good with XOR and
exponents. Run both.

**Q7. How does this relate to MFA, SSO (SAML/OAuth) or certificate-based device login at JumpCloud?**
* **Replay protection:** SAML messages have an expiry time (`NotOnOrAfter`) and an ID that is
  remembered; OAuth codes work only once. That's the same as our time limit + "already seen" memory.
* **Mutual authentication:** **mTLS** and certificate-based device login make **both** the device
  and the server show certificates. Our protocol does the same, with the base station as the
  trusted centre.
* **MFA:** TOTP codes (the 6-digit app codes) are time-based one-time values with about a ±30
  second window, like our 2-second window. Push-notification MFA is challenge–response.
* **Revocation:** like disabling a user or device in a directory, or a certificate revocation list.
* **Key update:** like rotating passwords or certificates.
* **Forward secrecy and KCI:** the same thinking that made TLS 1.3 drop old static RSA key exchange.

## 9.5 More questions you may get

| Question | Short answer |
|---|---|
| Why ECC and not RSA for IoT? | The same security with much smaller keys (256-bit vs 3072-bit), faster, and less data and memory. |
| Why not just use TLS / DTLS? | Real products should, if the device can afford it! This project studies a lighter protocol for very small devices, and shows what TLS does inside. DTLS 1.3 with PSK + ECDHE gives similar properties. |
| What if a device's clock is wrong? | Its messages are rejected as too old. It needs time sync from the base station, or the protocol could switch to nonces. |
| Why HMAC instead of hashing key + message? | SHA-256 length-extension attacks. |
| Why GCM, and what is its biggest danger? | It is encryption plus a tamper check. Its biggest danger is a **repeated nonce**. We use a counter, so it can't repeat. |
| What would you improve? | Signature-based cluster-head login (against KCI), changing fake names for privacy, tests on a real chip (ESP32 / STM32), running AVISPA and ProVerif, and a comparison with DTLS. |

---

# Part 10: A tour of the code

| File | What to read it for |
|---|---|
| `src/iotauth/common/encoding.py` | safe joining of fields (**start here**, about 40 lines) |
| `src/iotauth/common/crypto.py` | short names for hash, MAC, HKDF, AES-GCM, AES-CTR, ECC |
| `src/iotauth/common/clock.py` | the "is it recent?" check (both directions), and a fake clock for tests |
| `src/iotauth/common/replay_cache.py` | the "already seen" memory, with a size limit |
| `src/iotauth/old_scheme/entities.py` | the old protocol; weaknesses F1–F6 are marked in comments |
| `src/iotauth/enhanced_scheme/messages.py` | **all the formulas** of the new protocol |
| `src/iotauth/enhanced_scheme/authentication.py` | the sensor, cluster head and base station logic, and the check order |
| `src/iotauth/runner.py` | a fake "network" where an attacker can see and change every message |
| `attacks/*.py` | each attack, readable from top to bottom |
| `src/iotauth/entities/*.py` | the same protocol running as real programs over the network |
| `formal/` | BAN proof, AVISPA files, our attack-finder |
| `bench/benchmark.py` | how time and size are measured |

**How one login flows through the code (new protocol):**
`SensorNode.start_auth` → `ClusterHead.on_m1` → `BaseStation.on_m2` → `ClusterHead.on_m3` →
`SensorNode.on_m4` → `ClusterHead.on_m5`. Then data goes through `seal_data` and `open_data`.

**When something is rejected**, the code raises an error with a short `.reason` (for example
`"stale-timestamp"`). See `common/errors.py`.

**Useful commands:**
```bash
make test                                   # run all tests
.venv/bin/python -m pytest -k replay -v     # only tests with "replay" in the name
PYTHONPATH=src:. .venv/bin/python -m attacks.mitm    # one attack
make demo                                   # watch real programs talk to each other
```

---

# Part 11: Test yourself

Try to answer each one first, then check the answer in brackets.

1. Why doesn't a timestamp alone stop replay?
   *(A copy sent within the 2-second window still passes. You also need the "already seen" memory.)*
2. Why is the "already seen" memory updated only after the MAC check?
   *(So fake messages can't fill it or block real ones.)*
3. What breaks if `ID_CH` is removed from `mac1`?
   *(An attacker could pass the sensor's real M1 through a different cluster head.)*
4. Why does `auth_SN` contain `T1` and `R_SN`?
   *(So the sensor knows it is the answer to **its own current** request, not an old one.)*
5. Why delete `r_SN` right after Diffie-Hellman?
   *(Forward secrecy.)*
6. What's the difference between replay and impersonation?
   *(Replay = sending a copy. Impersonation = making a new fake message.)*
7. Why is AES-CTR without a MAC dangerous, even when the key is secret?
   *(Bit-flipping: an attacker can change the data without reading it.)*
8. In BAN logic, which rule can never be used on the old protocol, and why?
   *(The nonce-verification rule, because nothing in its messages is fresh.)*
9. What does "SAFE" from AVISPA **not** promise?
   *(Safety for any number of sessions, safety against real-world crypto problems, or bug-free code.)*
10. What weakness does the new protocol still have, and how could it be fixed?
    *(KCI. Fix it with signature-based cluster-head authentication.)*
11. Why is the device's role inside RS?
    *(So a sensor's secret can never work as a cluster head's secret.)*
12. Why are unfinished logins stored by the handle `H(ID_SN, mac1)` and not by `ID_SN`?
    *(So a fake M1 cannot overwrite a real login that is in progress.)*

---

# Part 12: One-page summary

```
DEVICES     SN (sensor) — CH (cluster head) — BS (base station, trusted, holds x_BS)
FACTORY     RS_i = H("MAKA-RS", ID_BS, x_BS, ID_i, role, Q_i, epoch)   (over a safe cable)
M1 SN→CH    ID_SN, ID_CH, T1, R_SN, MAC(RS_SN, …)
M2 CH→BS    ID_CH, T2, R_CH, M1, MAC(RS_CH, …M1)
M3 BS→CH    T3, auth_CH = MAC(RS_CH, R_SN, R_CH, T2, T3), auth_SN = MAC(RS_SN, R_SN, R_CH, T1, T3)
M4 CH→SN    R_CH, T3, auth_SN, T4, MAC(K_conf, …T4)
M5 SN→CH    T4, MAC(K_conf, …T4)
KEY         HKDF(r_SN·r_CH·G, H(T1,T3), IDs + R_SN + R_CH) → K_enc + K_conf ; delete r_SN, r_CH
DATA        AES-GCM with K_enc, nonce = direction + counter, counter must always go up
CHECK ORDER time → ID / role / blocked? → MAC → "already seen" → elliptic-curve maths
GOALS       mutual auth ✔  key secret ✔  forward secrecy ✔  key confirmation ✔  anti-replay ✔  DoS ✔
LIMITS      KCI if RS_SN is stolen · clocks within 2 s · IDs sent openly · radio jamming
OLD FLAWS   token never changes · CH proves nothing · stores things for anyone ·
            sensor checks nothing · key is sent, not agreed · no tamper check on data
```
