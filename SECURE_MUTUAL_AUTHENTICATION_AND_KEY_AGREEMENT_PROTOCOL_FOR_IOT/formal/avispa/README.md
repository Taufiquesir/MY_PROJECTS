# AVISPA models (explained in simple words)

## What is AVISPA?

**AVISPA** stands for *Automated Validation of Internet Security Protocols and Applications*. It
is a free tool that **automatically searches for attacks** on a security protocol.

1. You describe the protocol in a special language called **HLPSL** (*High-Level Protocol
   Specification Language*).
2. You tell it what must stay **secret**, and who must be **sure about whom**.
3. AVISPA plays the attacker. It tries every combination of copying, changing and faking messages.
4. It answers **SAFE** (no attack found) or **UNSAFE**, and for UNSAFE it shows the **attack
   trace**, the exact list of messages the attacker sends.

**SPAN** is the friendly window program (GUI) for AVISPA. It is easiest to use as a ready-made
virtual machine (VM).

---

## The files in this folder

| File | Protocol | What AVISPA should say |
|---|---|---|
| `old.hlpsl` | the old, weak protocol | **UNSAFE**. The attacker replays the sensor's token, and replays the old key message to the sensor. |
| `enhanced.hlpsl` | the new protocol | **SAFE** for all goals: the session key and both random values stay secret, and all 4 "who is sure about whom" checks pass. |
| `run_avispa.sh` | — | runs both files with both search engines and saves the output |

> ⚠️ **Status: these models have NOT been run yet.** AVISPA could not be installed on the
> computer where this project was built (the website was unreachable, and the tool needs an old
> 32-bit Linux setup). Please run them yourself, using the steps below, and save the screenshots
> in a `results/` folder. **Only after that** should you write "AVISPA: SAFE" on your resume.

---

## The two search engines (back-ends)

| Name | Full name | How it works (simple words) | Good at |
|---|---|---|---|
| **OFMC** | On-the-Fly Model Checker | builds the tree of possible attacker moves step by step, only as far as needed | finding attacks quickly |
| **CL-AtSe** | Constraint-Logic-based Attack Searcher | turns the protocol into equations ("constraints") and solves them | maths features like XOR and exponents |

Run **both**. If both say SAFE, you can be more confident.

> **Note:** AVISPA only checks the **number of sessions you list** (we list 4). "SAFE" means
> "no attack in these sessions". It does not prove safety for every possible number of sessions.

---

## How to run it, step by step

1. **Get the SPAN virtual machine.** Search the web for "SPAN AVISPA virtual machine". It is a
   VirtualBox image that already has AVISPA installed.
2. **Install VirtualBox** and import the image.
3. **Copy this `formal/avispa` folder** into the VM (a shared folder or a USB drive works).
4. **Run** in the VM's terminal:
   ```bash
   cd formal/avispa
   ./run_avispa.sh
   ```
   Or, in the SPAN window: *File → Open* the `.hlpsl` file → choose **OFMC** → press *Execute*.
   Then repeat with **CL-AtSe**.
5. **Take screenshots** of each result window. Save them as `results/old_ofmc.png`,
   `results/enhanced_ofmc.png` and so on.
6. **Add the results** to `README.md` and `REPORT.md`.

---

## How to read the output

A SAFE result looks like this:
```
% OFMC
SUMMARY
  SAFE                          ← no attack found
DETAILS
  BOUNDED_NUMBER_OF_SESSIONS    ← checked only the sessions we listed
```

An UNSAFE result adds an **ATTACK TRACE** like this:
```
i -> (bs,3) : ch.sn.h(sn.ksn)   ← the attacker "i" sends the old token to the base station again
```
`i` always means the **intruder** (the attacker).

---

## How to read an HLPSL file (a short tour)

| HLPSL piece | Simple meaning |
|---|---|
| `role sensor (...)` | the program of one participant |
| `played_by SN` | which agent runs this program |
| `channel(dy)` | a network the attacker fully controls (Dolev-Yao) |
| `State = 0 /\ RCV(X) =|> State' := 2 /\ SND(Y)` | "if I am in state 0 and receive X, move to state 2 and send Y" |
| `T1'` (with a dash) | the **new** value of T1 (just received or just created) |
| `new()` | create a fresh random value. We use it for timestamps too, because AVISPA has no clock. |
| `exp(G, R)` | the elliptic-curve point `R·G` |
| `H(A.B.C)` | hash of A, B and C joined together (the `.` means "joined") |
| `witness(A, B, id, X)` | "A wants B to be sure about value X" |
| `request(B, A, id, X)` | "B is now sure that A sent X". If this happens without a matching witness, or twice for one witness (a replay), AVISPA reports an attack. |
| `secret(X, id, {A, B})` | "only A and B may ever know X" |
| `session(...)` | one run of the protocol with chosen players |
| `session(i, ch, bs, ...)` | a run where **the attacker plays the sensor** (an insider) |
| `intruder_knowledge = {...}` | what the attacker knows at the start |
| `goal ... end goal` | the list of things to check |

---

## If AVISPA shows an error while reading the file

| Problem | Fix |
|---|---|
| "variable not declared" | add it under `local` in the role, or under `const` in `environment` |
| a received value is not recognised | the **first** time a value is received it needs a dash (`T1'`); later uses have no dash |
| CL-AtSe complains about `exp` | try `--typed_model=no` |
| the run takes very long | remove one `session(...)` line from `environment` and try again |
