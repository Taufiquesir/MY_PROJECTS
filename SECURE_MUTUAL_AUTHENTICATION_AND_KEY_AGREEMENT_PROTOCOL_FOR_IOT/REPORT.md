# Project report: Secure Mutual Authentication & Key Agreement for IoT

This report explains **what was done**, **what was found**, and **what the numbers mean**, in
simple words.

---

## 1. The problem

In an IoT network (for example, sensors in a smart building):

* small **sensors** send readings to a **cluster head**;
* cluster heads send them to a **base station** (the main gateway);
* everything travels **by radio**, so anyone can listen in and anyone can send fake messages.

Every device must therefore **prove who it is**, and each pair of devices that talks must get a
**fresh secret key**.

In 2019, Harbi et al. showed that an older protocol called **ICMDS** (Mehmood et al. 2017) has 5
security problems:

1. **Replay**: an old recorded message is accepted again.
2. **Denial of Service (DoS)**: fake requests can lock out real devices.
3. **Impersonation**: an attacker can pretend to be a real device.
4. **No mutual authentication**: the sensor never checks that the other side is real.
5. **No session key agreement**: there is no fresh key per conversation.

They proposed a new protocol, **MAKA**, based on elliptic-curve cryptography (ECC), and checked it
with **BAN logic** and **AVISPA**.

**What this project did:**
1. rebuilt the weak protocol;
2. attacked it (6 attacks);
3. built a MAKA-style safer protocol;
4. attacked it again;
5. checked it with formal tools;
6. measured the cost.

> ⚠️ The exact message formulas are my own reconstruction, because the papers are paywalled. See
> `docs/PAPER_ALIGNMENT.md`.

---

## 2. Attack results

**SUCCESS** = the attacker won (bad). **BLOCKED** = the attack was stopped (good).

| Attack | What the attacker tries | Old | New |
|---|---|---|---|
| Replay | send a recorded login again an hour later | SUCCESS | BLOCKED |
| Impersonation | write a new fake message as a real device | SUCCESS | BLOCKED |
| DoS | send 1000 fake/copied requests to fill the base station | SUCCESS | BLOCKED |
| Man-in-the-middle | change "temp=25" into "temp=95" on the way; swap in its own key values | SUCCESS | BLOCKED |
| Fake cluster head | answer the sensor with an old key message | SUCCESS | BLOCKED |
| Steal a device later | steal the sensor's key and decrypt old recorded data | SUCCESS | BLOCKED |

**Why each attack fails on the new protocol (simple words):**

| Attack | Reason it fails |
|---|---|
| Replay | Every message has a time. Old ones are rejected. Copies sent within 2 seconds are caught by the "already seen" memory. |
| Impersonation | Every message carries a MAC proof that needs the device's secret. The attacker doesn't have it. |
| DoS | Cheap checks run first. All 1000 fakes were rejected, with zero heavy maths and nothing stored. A real new sensor could still join. |
| Man-in-the-middle | AES-GCM detects any change to data. Any changed key value breaks a MAC proof. |
| Fake cluster head | The base station's note to the sensor contains the sensor's own fresh values, so an old note does not match. |
| Steal a device later | The session key came from one-time random values that were deleted. Even with every long-term key stolen, old data stays locked. |

---

## 3. Formal verification results

### Our symbolic attack-finder (runs on this computer, `make formal`)

| Protocol | Question | Result |
|---|---|---|
| old | Can the attacker log in again with an old message? | ATTACK FOUND |
| old | Can the attacker pretend to be another cluster head? | ATTACK FOUND |
| old | Can the attacker fool the sensor with an old key message? | ATTACK FOUND |
| old | Is the key secret if nothing is stolen? | SAFE |
| old | Is old data safe if the sensor's key is stolen later? | ATTACK FOUND |
| new | Base station sure about the sensor? | SAFE |
| new | Base station sure about the cluster head? | SAFE |
| new | Sensor sure about the cluster head? | SAFE |
| new | Cluster head sure about the sensor? | SAFE |
| new | Session key secret? | SAFE |
| new | Old data safe even if ALL long-term keys are stolen later? | SAFE |
| new | If the sensor's own secret is stolen, can the attacker pose as its cluster head? | ATTACK FOUND (known weakness) |

### BAN logic
All **8 goals** were proved for the new protocol (`formal/ban_logic_proof.md`). For the old
protocol, the proof gets stuck because **nothing in its messages is fresh**.

### AVISPA
The models are ready in `formal/avispa/`. **Still to do:** run them in the SPAN virtual machine,
and paste the OFMC and CL-AtSe results and screenshots here.

---

## 4. Performance results (`make bench`)

**Machine:** a Linux laptop, Python 3.12. Each measurement was repeated 300 times, and we report
the **median** (the middle value).

> Times change between runs, depending on how busy the computer is (in our runs, the new
> protocol's sensor time was between 0.34 and 0.67 ms). The **ratios stay the same**. Full latest
> numbers: `bench/results/results.md`.

### CPU time per login (one typical run)

| Device | Old | New | How many times more |
|---|---|---|---|
| Sensor | 0.025 ms | 0.34 ms | ~13× |
| Cluster head | 0.022 ms | 0.37 ms | ~16× |
| Base station | 0.050 ms | 0.11 ms | ~2× |

### Data sent per login

| Old (4 messages) | New (5 messages) |
|---|---|
| 36 + 40 + 72 + 40 = **188 bytes** | 113 + 222 + 112 + 153 + 48 = **648 bytes** |

### Cost of fake requests for the base station

| Case | Time |
|---|---|
| Real request | ~112 µs |
| Copied (replayed) request, rejected | ~24 µs |
| Forged request, rejected | ~12 µs (**11%** of a real one), and **nothing is stored** |

![CPU time per device](bench/results/computation_per_entity.png)
![Bytes per message](bench/results/communication_per_message.png)

### What this means

* The new protocol costs more, mostly because of **2 elliptic-curve operations on each side**.
  That is the price of a real session key and of forward secrecy.
* It is still **well under 1 millisecond** on a laptop, and it happens **once per login**, not
  once per reading.
* On a real sensor chip, elliptic-curve maths is much slower. Measure on the real board.

---

## 5. Honest limits

1. **Stolen-secret trick (KCI).** If a sensor's own secret RS is stolen, the attacker can pretend
   to be the cluster head *to that one sensor*. Reduced by revocation and key update. A full fix
   would make cluster heads prove themselves with digital signatures.
2. **Clocks must roughly agree (within 2 seconds).** A device with a wrong clock is locked out
   until its clock is corrected.
3. **No protocol can stop radio jamming** or a pure flood of radio noise.
4. **Numbers come from a laptop in Python**, not from a real sensor chip.
5. **AVISPA has not been run yet.**

---

## 6. Resume points (using real numbers from this project)

* Reproduced **6 attacks** (replay, impersonation, DoS, man-in-the-middle, fake cluster head,
  decrypting past traffic) on a published IoT key-distribution protocol (ICMDS). **All 6 were
  blocked** by an ECC-based mutual authentication and key agreement protocol I implemented in
  Python (P-256 ECDH, HKDF, AES-GCM).
* Verified the protocol with a **BAN logic proof (8/8 goals)** and a **Dolev-Yao symbolic attack
  checker** (all secrecy, authentication and forward-secrecy goals safe), backed by **78
  automated tests**.
* Measured **under 1 ms** sensor-side login cost and **648 bytes** per login. Fake requests are
  rejected at **11%** of the cost of a real one, with nothing stored.
* *(After you run AVISPA, add: "AVISPA OFMC / CL-AtSe: SAFE".)*
