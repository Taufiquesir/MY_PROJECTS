# Phase 1: Design notes (in simple words)

This file explains **who** is in the system, **what messages** they send, **what the attacker can
do**, and **what "secure" means** for us. Read it before reading the code.

---

## 1. The devices (we call them "entities")

| Short name | Full name | Real-life example | How strong is it? | Do we trust it? |
|---|---|---|---|---|
| **BS** | Base Station | the main gateway or cloud hub of a building | powerful, always plugged in | **Yes, fully.** It holds the master secret `x_BS`. |
| **CH** | Cluster Head | a stronger box on each floor that collects readings | medium | Only **after** it proves who it is. |
| **SN** | Sensor Node | a temperature, door or smoke sensor | very weak CPU, small battery | Only **after** it proves who it is. |
| **A** | Attacker | anyone with a radio | as strong as the whole network | **Never.** |

**How they are connected:** many sensors connect to one cluster head, and many cluster heads
connect to one base station. This shape is called a **cluster-based network**.

```
   SN  SN  SN          SN  SN  SN
     \  |  /             \  |  /
       CH-1                CH-2
          \               /
           \             /
              BS (base station)
```

> **Note about the project plan.** The plan talks about "sensor, gateway, user". In this paper's
> setting, the **gateway is the base station**, and there is **no human user with a password**:
> devices log in, not people. So the plan's "wrong password" test becomes a "wrong device secret"
> test (`test_wrong_secret_is_rejected`).

---

## 2. The OLD protocol (the weak one)

### 2.1 What each device stores before it is installed

* The **base station** keeps a list: "device ID → that device's secret key K".
* Each **device** keeps only its own secret key K.
* The base station also has a **key pool** of 64 slots. Every join uses one slot.

### 2.2 The messages

```mermaid
sequenceDiagram
    autonumber
    participant SN as Sensor node
    participant CH as Cluster head
    participant BS as Base station
    Note over SN,BS: Before installation: BS stores ID→K_i ; each device stores its own K_i
    SN->>CH: O1: JOIN, ID_SN, token = H(ID_SN‖K_SN)   (the SAME every time!)
    CH->>BS: O2: ID_CH, ID_SN, token                  (CH proves nothing)
    Note over BS: check token, use one key-pool slot, make new key K_SC
    BS->>CH: O3: ID_SN, K_SC locked with K_CH, K_SC locked with K_SN
    CH->>SN: O4: ID_CH, K_SC locked with K_SN
    Note over SN: accept the key (checks nothing)
    SN->>CH: DATA: reading encrypted with AES-CTR (no tamper check)
```

**Reading the symbols:** `H(...)` is a hash (a fingerprint). `‖` means "joined together". "Locked
with K" means encrypted with key K.

### 2.3 What is wrong with it

| Code | Problem | Simple example | Attack file |
|---|---|---|---|
| F1 | The token never changes | A ticket with no date: copy once, use forever | `attacks/replay.py` |
| F2 | The cluster head doesn't prove its identity | Anyone can say "I am CH-2" | `attacks/impersonation.py` |
| F3 | The base station uses a key slot for every request | Fakes fill all 64 slots; real sensors can't join | `attacks/dos.py` |
| F4 | The sensor doesn't check who sent O4, or when | It accepts an old copy from a fake cluster head | `attacks/no_mutual_auth.py` |
| F5 | The key is **sent** (locked with K_SN), not **agreed** | Steal K_SN later and unlock all old keys | `attacks/forward_secrecy.py` |
| F6 | Data has no tamper check | Change "25" into "95" without knowing the key | `attacks/mitm.py` |

---

## 3. The NEW protocol (the safer one), 5 steps

### Step 1: Initialization
The base station chooses the shared settings:
* the elliptic curve **P-256** with its starting point **G** (everyone knows these);
* the hash function **SHA-256**;
* the time limit **ΔT = 2 seconds**.

It also makes its master secret `x_BS` and its public key `P_BS = x_BS · G`.

### Step 2: Key generation
Each device makes its own key pair:
* a private key `d_i`, which **never leaves the device**;
* a public key `Q_i = d_i · G`, which can be shared.

### Step 3: Registration (once, in the factory, over a safe cable)
```
device → BS : my ID, my role (sensor or cluster head), my public key Q_i
BS          : RS_i = H("MAKA-RS", ID_BS, x_BS, ID_i, role_i, Q_i, epoch_i)
BS → device : RS_i, epoch, ID_BS, P_BS
```
* `RS_i` is the device's **personal secret**, shared only with the base station.
* The base station does **not** need to store RS_i. It can recompute it from `x_BS` any time.
* `epoch` is a version number. It starts at 0 and increases when the secret is updated.

### Steps 4 and 5: Authentication and session key

```mermaid
sequenceDiagram
    autonumber
    participant SN as Sensor node
    participant CH as Cluster head
    participant BS as Base station
    Note over SN: pick random r_SN, compute R_SN = r_SN·G, T1 = now
    SN->>CH: M1: ID_SN, ID_CH, T1, R_SN, mac1 = MAC(RS_SN, ID_SN‖ID_CH‖T1‖R_SN)
    Note over CH: T1 recent? not a copy? pick random r_CH, R_CH = r_CH·G, T2 = now
    CH->>BS: M2: ID_CH, T2, R_CH, M1, mac2 = MAC(RS_CH, ID_CH‖T2‖R_CH‖M1)
    Note over BS: times recent → IDs known and not blocked → mac2 OK → mac1 OK → not seen before → points valid
    BS->>CH: M3: T3, auth_CH = MAC(RS_CH, …R_SN‖R_CH‖T2‖T3), auth_SN = MAC(RS_SN, …R_SN‖R_CH‖T1‖T3)
    Note over CH: check auth_CH → shared secret Z = r_CH·R_SN → make keys → delete r_CH
    CH->>SN: M4: R_CH, T3, auth_SN, T4, conf_CH = MAC(K_conf, ID_CH‖ID_SN‖T4)
    Note over SN: check auth_SN → Z = r_SN·R_CH → make keys → check conf_CH → delete r_SN
    SN->>CH: M5: T4, conf_SN = MAC(K_conf, ID_SN‖ID_CH‖T4)
    SN-->>CH: DATA: reading encrypted with AES-GCM (with tamper check) + counter
```

**The same thing in plain words:**
1. **M1:** the sensor says "I am SN-1, I want CH-1, here is the time and a fresh random value,
   and here is a proof only I can make."
2. **M2:** the cluster head adds its own time, fresh random value and proof, and passes
   everything to the base station.
3. **The base station checks everything**, cheapest checks first.
4. **M3:** the base station sends two notes. To the cluster head: "the sensor is real". To the
   sensor: "the cluster head is real".
5. **M4 and M5:** the sensor and cluster head each compute the same shared secret (ECDH), turn
   it into keys, prove to each other that they have the same key, and delete their random values.

### Extra features

* **Revocation (blocking a lost or stolen device):** the base station marks the device as
  blocked and sends a **signed** notice to the cluster heads. Only the real base station can sign it.
* **Key update:** a device asks for a new secret. It must prove it has **both** its old secret
  RS **and** its private key `d_i`. The version number (epoch) goes up, and the old secret stops working.

---

## 4. The attacker model (Dolev-Yao), in simple words

We assume the attacker **owns the network**. The attacker **can**:
* read every message;
* stop, delay or reorder messages;
* send a saved copy of an old message again (replay);
* write new messages and claim any identity;
* own a real, registered device (an "insider");
* in some tests, steal a device **later** and read all its memory.

The attacker **cannot** break good cryptography:
* cannot get the input back from a SHA-256 hash;
* cannot make a correct MAC or AES-GCM tag without the key;
* cannot find a private key from a public key on P-256.

**Not covered:** radio jamming, physical tricks like measuring power use, and a base station that
is hacked while a session is running.

---

## 5. Security goals (what "secure" means here)

| Goal | Simple meaning | How we achieve it |
|---|---|---|
| Mutual authentication | Every pair of devices knows the other one is real | MAC proofs + the base station's two notes |
| Session key secrecy | Only the sensor and cluster head know the session key | ECDH + HKDF |
| Fresh key | A new key for every login | new random values each time |
| Forward secrecy | Stealing keys later doesn't reveal old data | random values are deleted |
| Freshness | Old copies are rejected | time limit + "already seen" memory + random values |
| Key confirmation | Each side knows the other has the same key | `conf_CH`, `conf_SN` |
| DoS resistance | Fake requests are cheap to reject, and nothing is stored | check order: time → ID → MAC → expensive math |
| Revocation and key update | Lost devices can be blocked; secrets can be changed | signed notice, epoch |
