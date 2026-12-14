# Secure Mutual Authentication & Key Agreement Protocol for IoT

> **In one sentence:** this project takes an old security protocol for IoT devices, breaks it
> in 6 different ways, builds a better protocol that stops all 6 attacks, checks the new
> protocol with formal (mathematical) tools, and measures how much extra time and data the
> security costs.

New to security? Start with the **[Beginner's Guide](docs/BEGINNER_GUIDE.md)**. It explains every
word used here from zero.

---

## Contents

1. [What problem are we solving?](#1-what-problem-are-we-solving)
2. [Words you need first (mini dictionary)](#2-words-you-need-first-mini-dictionary)
3. [The research paper behind this project](#3-the-research-paper-behind-this-project)
4. [Results in short](#4-results-in-short)
5. [How to run everything](#5-how-to-run-everything)
6. [What is in each folder](#6-what-is-in-each-folder)
7. [Phase 1: understand and design](#phase-1--understand-and-design)
8. [Phase 2: build the old protocol and break it](#phase-2--build-the-old-protocol-and-break-it)
9. [Phase 3: build the new, safer protocol](#phase-3--build-the-new-safer-protocol)
10. [Phase 4: attack the new protocol and test it](#phase-4--attack-the-new-protocol-and-test-it)
11. [Phase 5: prove it is secure (formal verification)](#phase-5--prove-it-is-secure-formal-verification)
12. [Phase 6: measure the cost](#phase-6--measure-the-cost)
13. [Phase 7: documentation](#phase-7--documentation)
14. [Every security decision, explained simply](#every-security-decision-explained-simply)
15. [What is still weak (honest limits)](#what-is-still-weak-honest-limits)

---

## 1. What problem are we solving?

Think of a **smart building**:

* Hundreds of tiny **sensors** measure temperature, smoke or open doors. They run on small
  batteries and have weak processors.
* Every floor has a stronger device called a **cluster head**. It collects the readings from the
  sensors on that floor.
* All cluster heads send data to one powerful **base station**. This is the main gateway that
  connects the building to the cloud.

All of these devices talk **by radio**. Radio is like shouting in a room: anyone nearby can hear
it, and anyone can shout fake messages too.

So we must answer four questions:

| Question | Security name |
|---|---|
| When a sensor says "I am Sensor-1", how do we know it is not lying? | **Authentication** |
| How does the sensor know the cluster head is real, and not a fake one? | **Mutual** authentication (both sides check each other) |
| How do the sensor and cluster head get a secret key that only they know? | **Key agreement** |
| How do we stop someone from recording a good message and sending it again later? | **Freshness** / anti-replay |

---

## 2. Words you need first (mini dictionary)

| Word | Simple meaning |
|---|---|
| **SN** (Sensor Node) | the small sensor device |
| **CH** (Cluster Head) | the stronger device for one group (cluster) of sensors |
| **BS** (Base Station) | the main, fully trusted gateway |
| **Attacker** | anyone with a radio who wants to cheat, spy or break things |
| **Key** | a secret number used to lock (encrypt) or sign data |
| **Session key** | a fresh secret key used for one conversation only |
| **Hash** | a "fingerprint" of data. Same input gives the same fingerprint; you can't go back from fingerprint to data |
| **MAC** | a fingerprint that needs a secret key to create. It proves "the sender knows the key" |
| **Encryption** | scrambling data so only the key holder can read it |
| **ECC** (Elliptic Curve Cryptography) | a modern kind of math for keys; small keys, strong security; good for tiny devices |
| **Timestamp** | the current time written inside a message, so old messages can be spotted |
| **Replay attack** | recording a real message and sending the same copy again later |
| **Forward secrecy** | even if a key is stolen in the future, old recorded messages stay secret |

---

## 3. The research paper behind this project

* **Main paper:** Y. Harbi, Z. Aliouat, A. Refoufi, S. Harous, A. Bentaleb, *"Enhanced
  authentication and key management scheme for securing data transmission in the internet of
  things"*, Ad Hoc Networks, vol. 94, 2019. ([link](https://doi.org/10.1016/j.adhoc.2019.101948))
* **The older protocol it breaks:** ICMDS, by Mehmood, Umar and Song, Ad Hoc Networks, 2017.

**What the paper says (from its public summary):**

1. The old ICMDS protocol has 5 problems: replay attack, denial-of-service attack, impersonation
   attack, no mutual authentication, and no session key.
2. The authors propose a new protocol (they call it **MAKA**) based on ECC, with 5 steps:
   initialization, key generation, node registration, node authentication, and session key
   agreement.
3. They check it with two formal tools: **BAN logic** and **AVISPA**.

> ⚠️ **Important honesty note.** Both papers are behind a paywall (you must pay or use a
> university login to read them). I could not download them. So:
> * The **overall design** (the devices, the 5 steps, the 5 problems) follows the paper.
> * The **exact formulas** inside each message are **my own reconstruction**, built to fix those 5
>   problems.
> * In an interview, say "a MAKA-style protocol based on Harbi et al. 2019", not "the exact
>   protocol from the paper".
>
> When you get the PDFs, follow [docs/PAPER_ALIGNMENT.md](docs/PAPER_ALIGNMENT.md) to swap in the
> paper's exact formulas. All formulas are in **one file**, so this is easy.

---

## 4. Results in short

### Attacks: old protocol vs new protocol

**SUCCESS** means the attacker won. **BLOCKED** means the protocol stopped the attack.

| Attack | What the attacker does | Old protocol | New protocol |
|---|---|---|---|
| Replay | records a real login and sends it again later | ❌ SUCCESS | ✅ BLOCKED |
| Impersonation | writes a new fake message pretending to be a real device | ❌ SUCCESS | ✅ BLOCKED |
| Denial of Service (DoS) | floods the base station with fake requests until real devices can't join | ❌ SUCCESS | ✅ BLOCKED |
| Man-in-the-middle (MITM) | sits in the middle and changes messages (for example 25°C → 95°C) | ❌ SUCCESS | ✅ BLOCKED |
| Fake cluster head | pretends to be the cluster head; the sensor can't tell | ❌ SUCCESS | ✅ BLOCKED |
| Steal a device, read old data | steals a sensor later and decrypts the old recorded data | ❌ SUCCESS | ✅ BLOCKED |

### Formal checks

| Check | Old protocol | New protocol |
|---|---|---|
| Our symbolic attack-finder (runs on this computer) | finds 4 attacks | all goals safe (plus 1 known weakness, explained below) |
| BAN logic proof | the proof gets stuck (nothing is fresh) | all 8 goals proved |
| AVISPA tool | expected: UNSAFE | expected: SAFE, **but not run yet** (tool could not be installed here) |

### Cost

| What | Old protocol | New protocol |
|---|---|---|
| Sensor CPU time per login | about 0.03–0.05 ms | about 0.35–0.7 ms (about **13×** more) |
| Data sent per login | 188 bytes | 648 bytes (about 3.4× more) |
| Cost for the base station to reject a fake request | (fakes are accepted) | only **11%** of a real request, and nothing is stored |

> The time changes from run to run, because it depends on how busy the computer is. The
> ratio (about 13×) stays the same. Exact numbers: [bench/results/results.md](bench/results/results.md).

### Tests

**78 automatic tests**, all passing.

---

## 5. How to run everything

You need Python 3.10 or newer and Linux/macOS (Windows works with small changes).

```bash
make setup     # one time: creates .venv and installs cryptography, matplotlib, pytest
make test      # runs all 78 tests
make attacks   # runs all 6 attacks on both protocols and prints SUCCESS / BLOCKED
make formal    # runs our symbolic attack-finder
make bench     # measures time and bytes, draws the charts
make demo      # starts real separate programs (base station, cluster head, sensor, attacker) talking over the network
make all       # all of the above
```

**What each command saves:**

| Command | Output file |
|---|---|
| `make attacks` | `attacks/results/attack_results.md` |
| `make formal` | `formal/dolev_yao/results.md` |
| `make bench` | `bench/results/results.md` and two `.png` charts |

> ⚠️ **Small trap:** if the path to this folder contains a special character such as `&`, the
> normal `pip` command inside `.venv` breaks. Using `.venv/bin/python -m pip ...` always works,
> and the Makefile already does this.

**Running one attack alone:**
```bash
PYTHONPATH=src:. .venv/bin/python -m attacks.replay
```

---

## 6. What is in each folder

```
src/iotauth/                 the main code
  common/                    shared tools: hashing, keys, encryption, clock, replay memory
  old_scheme/                the OLD, weak protocol (each weakness is marked F1..F6 in comments)
  enhanced_scheme/           the NEW, safer protocol (one file per step)
  entities/                  versions that run as real separate programs over the network
  runner.py                  runs a full login in memory and lets an "attacker" see every message
attacks/                     one file per attack + run_all.py
formal/                      BAN logic proof, AVISPA models, our symbolic attack-finder
tests/                       the 78 automatic tests
bench/                       speed and size measurements + charts
docs/                        design notes, paper notes, beginner's guide, reference documents
REPORT.md                    the final results report
```

---

## Phase 1: Understand and design

📄 Details: [docs/design.md](docs/design.md)

**What I did:**
1. Listed the devices (sensor, cluster head, base station) and what each one stores.
2. Wrote down every message of both protocols.
3. Drew a **sequence diagram** for each (a picture showing who sends what, in which order).
4. Wrote the **threat model**, which describes what the attacker can do. We use the
   **Dolev-Yao model**: the attacker controls the whole network. They can read, block, change,
   copy and fake any message, but they cannot break good cryptography (for example, they cannot
   guess a key).
5. Wrote the **security goals** (what "secure" means for us).

---

## Phase 2: Build the old protocol and break it

📄 Code: [src/iotauth/old_scheme/entities.py](src/iotauth/old_scheme/entities.py)
📄 Attacks: [attacks/](attacks/)

### How the old protocol works (4 messages)

```
O1  Sensor → Cluster head   : "JOIN", my ID, token = Hash(my ID + my secret key)
O2  Cluster head → Base     : cluster head's ID, sensor's ID, token
O3  Base → Cluster head     : a new key, locked for the cluster head and locked for the sensor
O4  Cluster head → Sensor   : the new key, locked for the sensor
Data: the sensor encrypts readings with AES-CTR (encryption only, no tamper check)
```

### Why it is weak, in plain words

| # | Weakness | Simple explanation |
|---|---|---|
| F1 | Token never changes | It's like a paper ticket with no date. Copy it once, use it forever. |
| F2 | Cluster head never proves who it is | Anyone can say "I am Cluster Head 2". |
| F3 | Base station spends memory on every request | Fake requests fill up its key storage; real devices get locked out. |
| F4 | Sensor checks nothing | It accepts any "here is your key" message, even an old copy. |
| F5 | Key is sent, not agreed | If the sensor's secret key is stolen later, every old key can be unlocked. |
| F6 | No tamper check on data | An attacker can change "25" into "95" without knowing the key. |

### Sample output (the attacks win)
```
[old] Replay of a recorded login          SUCCESS
      - one hour later, attacker replays O1: ACCEPTED
[old] DoS (flood the base station)         SUCCESS
      - genuine new sensor tries to join: rejected (key pool full)
[old] MITM (tamper data)                   SUCCESS
      - cluster head received 'temp=95' (sensor sent 'temp=25') and could not notice
```

---

## Phase 3: Build the new, safer protocol

📄 Code: [src/iotauth/enhanced_scheme/](src/iotauth/enhanced_scheme/)

### The 5 steps

| Step | File | What happens (simple words) |
|---|---|---|
| 1. Initialization | `initialization.py` | The base station picks the settings (curve P-256, SHA-256, 2-second time limit) and makes its own master secret key. |
| 2. Key generation | `key_generation.py` | Each device makes its own key pair: a private key (kept secret) and a public key (can be shared). |
| 3. Registration | `registration.py` | In the factory, each device gets a personal secret called **RS** from the base station. |
| 4. Authentication | `authentication.py` | Messages M1 to M5: everyone proves who they are. |
| 5. Session key | `session_key.py` | Sensor and cluster head create a fresh shared key using ECDH (explained below). |

Extra files:

| File | Job |
|---|---|
| `messages.py` | **all the formulas in one place** |
| `secure_channel.py` | encrypts sensor readings with AES-GCM (encryption **plus** tamper check) |
| `maintenance.py` | **revoke** a stolen device; **update** a device's secret |

### The new login, message by message

```
M1  Sensor → Cluster head : sensor ID, cluster head ID, time T1, sensor's one-time public value R_SN,
                            proof1 = MAC(sensor's secret RS_SN, all of the above)
M2  Cluster head → Base   : cluster head ID, time T2, its one-time public value R_CH, the whole M1,
                            proof2 = MAC(cluster head's secret RS_CH, all of the above)
M3  Base → Cluster head   : time T3,
                            note for CH = MAC(RS_CH, "the sensor is real, R_SN is its value")
                            note for SN = MAC(RS_SN, "the cluster head is real, R_CH is its value")
M4  Cluster head → Sensor : R_CH, T3, the note for SN, time T4, "I have the key" proof
M5  Sensor → Cluster head : time T4, "I have the key too" proof
```

**The key idea in simple words:**
* Every message has a **time** and a **random one-time value**, so old copies are useless.
* Every message has a **proof (MAC)** that only the real device could make.
* The base station acts like a **trusted friend** who tells each side "the other one is real".
* The sensor and cluster head then **build a shared secret together** using **ECDH**. The secret
  itself never travels on the radio. They then **throw away** their one-time values, so nobody
  can rebuild the key later.

### The demo over a real network (`make demo`)
```
[BS]   M2 from CH-1: accepted, M3 sent
[SN-1] mutually authenticated with CH-1, session key agreed
[CH-1] reading from SN-1: temperature=29.1C
[ATTACKER] replaying sniffed M1 of SN-1
[CH-1] M1 from SN-1 REJECTED: replayed-m1
[DEMO] network replay attack on old scheme: SUCCESS
[DEMO] network replay attack on enhanced scheme: BLOCKED
```

---

## Phase 4: Attack the new protocol and test it

All 6 attacks were run again on the new protocol. **All 6 are BLOCKED.**

| Attack | Why it fails now (simple words) |
|---|---|
| Replay | Old time → rejected. Copy sent within 2 seconds → the "already seen" memory rejects it. |
| Impersonation | The attacker can't make the MAC proof without the secret RS. |
| DoS | Cheap checks run first. A fake is rejected in a few microseconds and nothing is stored. |
| MITM | Any change breaks a MAC or the AES-GCM tamper check. |
| Fake cluster head | The base station's note to the sensor includes the sensor's own fresh values, so an old note won't fit. |
| Steal a device later | The session key came from one-time values that were deleted, so stolen long-term keys don't help. |

**The 78 tests check, among other things:**
* correct login, and a different key every time;
* wrong secret (like a wrong password), unknown device, a sensor pretending to be a cluster head;
* a message that is too old, a message from the "future", a small normal delay (allowed);
* replayed messages, changed fields in every message, changed or repeated data packets;
* broken or missing fields, invalid elliptic-curve points;
* device revocation and key update;
* the symbolic attack-finder's own rules.

---

## Phase 5: Prove it is secure (formal verification)

**Formal verification** means checking security with math and logic, not only with tests.
Tests only check the attacks we thought of. Formal tools check *all* attacks inside a model.

| Tool | What it does (simple words) | File | Result |
|---|---|---|---|
| **BAN logic** | A logic of "beliefs". We prove step by step that each device is *right to believe* "the other side is real" and "we share a fresh key". | [formal/ban_logic_proof.md](formal/ban_logic_proof.md) | All 8 goals proved. For the old protocol the proof gets stuck. |
| **AVISPA** | A professional tool that searches automatically for attacks. | [formal/avispa/](formal/avispa/) | Models written. **Not run yet**: run them in the SPAN virtual machine. |
| **Our symbolic attack-finder** | A small Python version of what AVISPA does, so we can run it here. | [formal/dolev_yao/](formal/dolev_yao/) | Old: 4 attacks found. New: everything safe except 1 known weakness. |

**Results of our attack-finder:**

| Protocol | Question | Answer |
|---|---|---|
| old | Can the attacker log in again with an old message? | ATTACK FOUND |
| old | Can the attacker pretend to be another cluster head? | ATTACK FOUND |
| old | Can the attacker fool the sensor with an old key message? | ATTACK FOUND |
| old | Is the key secret if no device is stolen? | SAFE |
| old | Is old data safe if the sensor's key is stolen later? | ATTACK FOUND |
| new | Can the attacker fake the sensor, the cluster head, or either side to the other? | SAFE (4 checks) |
| new | Can the attacker learn the session key? | SAFE |
| new | Is old data safe even if ALL long-term keys are stolen later? | SAFE |
| new | If the sensor's own secret RS is stolen, can the attacker pretend to be the cluster head to that sensor? | ATTACK FOUND (known weakness, see below) |

---

## Phase 6: Measure the cost

📄 Full numbers: [bench/results/results.md](bench/results/results.md)

![CPU time per device](bench/results/computation_per_entity.png)
![Bytes per message](bench/results/communication_per_message.png)

**What these charts tell us, in simple words:**
* The new protocol uses more CPU time, mostly because of 2 elliptic-curve operations on each side.
  That is the price of a real session key and forward secrecy.
* It is still **less than 1 millisecond** on a laptop. And it happens **once per login**, not
  once per reading.
* On a real tiny sensor chip, elliptic-curve math is much slower. Measure on the real board
  before claiming numbers.
* For the base station, a fake request costs only about 11% of a real one, and nothing is stored.
  That is what makes DoS attacks hard.

---

## Phase 7: Documentation

| File | For whom |
|---|---|
| [README.md](README.md) | everyone: start here |
| [docs/BEGINNER_GUIDE.md](docs/BEGINNER_GUIDE.md) | beginners: every word and every step explained from zero |
| [docs/design.md](docs/design.md) | the design: devices, messages, diagrams, attacker model |
| [docs/PAPER_ALIGNMENT.md](docs/PAPER_ALIGNMENT.md) | what came from the paper vs what I built myself |
| [formal/ban_logic_proof.md](formal/ban_logic_proof.md) | the BAN logic proof, explained line by line |
| [formal/avispa/README.md](formal/avispa/README.md) | how to run AVISPA |
| [REPORT.md](REPORT.md) | the final report and resume points |
| [docs/references/README.md](docs/references/README.md) | the reference documents and papers |

---

## Every security decision, explained simply

| What we do | Why (simple words) |
|---|---|
| Put the length of each field in front of it before hashing | So "ab"+"c" and "a"+"bc" give different fingerprints. Otherwise an attacker could shift letters between fields. |
| Compare MACs in "constant time" | A normal comparison stops at the first wrong byte. By timing it, an attacker could guess the MAC byte by byte. |
| Time limit **and** "already seen" memory | The time limit alone still allows a copy sent within 2 seconds. The memory catches it. |
| Add to the "already seen" memory only **after** the MAC check passes | Otherwise attackers could fill the memory with junk. |
| Cheap checks first, expensive checks last | Fakes are thrown away before they cost much CPU (DoS protection). |
| Put the device's role (sensor / cluster head) inside its secret | A sensor's secret can never be used as a cluster head's secret. |
| Check every elliptic-curve point is valid | A fake "point" not on the curve can leak private key bits (invalid-curve attack). |
| Make the session key depend on both IDs and both one-time values | A key for one pair of devices can never be reused for another pair. |
| Two separate keys: one to encrypt, one to confirm | Good practice: one key, one job. |
| Delete the one-time secret values right after use | Forward secrecy: a later theft can't rebuild old keys. |
| AES-GCM with a counter as the nonce | GCM breaks badly if a nonce repeats. A counter never repeats. |
| Track half-finished logins by a unique handle | A fake message can't overwrite a real login in progress. |
| Revocation messages are signed by the base station | Only the real base station can say "block this device". |
| Key update needs two secrets (RS **and** the private key) | Stealing just one secret is not enough to take over a device. |

---

## What is still weak (honest limits)

1. **Stolen-secret trick (KCI, key-compromise impersonation).** If an attacker steals a sensor's
   own secret RS, they can pretend to be the cluster head *to that one sensor*. They still can't
   read other sensors' data or old data. Reduced by revocation and key update. A full fix: the
   cluster head proves itself with a digital signature.
2. **Clocks must roughly agree (within 2 seconds).** A device with a wrong clock gets locked out
   until its clock is fixed.
3. **Device IDs are sent openly.** A listener can see *which* sensor is talking (not *what* it says).
4. **Radio jamming** can't be stopped by any protocol.
5. **Numbers are from a laptop**, not from a real sensor chip.
6. **AVISPA has not been run yet.**

---

## Academic use

This is an educational project for study and job preparation. Please cite Harbi et al. (2019) for
the protocol idea and Mehmood et al. (2017) for the old protocol.
