# Symbolic attack-finder results (Dolev-Yao model)

How it works, in simple words: the attacker records one full honest login, may steal some keys,
and then tries to build a message that a device would accept in a NEW login, or tries to build the secret key.

* **ATTACK FOUND**: the attacker can do it, so the goal is broken.
* **SAFE**: the attacker cannot do it inside this model.

Re-create this file with `make formal`.

| Scheme | Goal | Result |
|---|---|---|
| old | BS authenticates SN in a new session (replay) | ATTACK FOUND |
| old | BS authenticates CH (O2 claiming CH2) | ATTACK FOUND |
| old | SN authenticates CH/BS (accepts O4) | ATTACK FOUND |
| old | Secrecy of K_SC (no compromise) | SAFE |
| old | Forward secrecy of K_SC (K_SN captured later) | ATTACK FOUND |
| enhanced | BS authenticates SN (new session) | SAFE |
| enhanced | BS authenticates CH (new session) | SAFE |
| enhanced | SN authenticates CH via BS (new session) | SAFE |
| enhanced | CH authenticates SN via BS (new session) | SAFE |
| enhanced | Secrecy of session key SK | SAFE |
| enhanced | Forward secrecy of SK (RS, d_i and x_BS leaked later) | SAFE |
| enhanced | KCI: RS_SN stolen -> impersonate CH to that SN [expected, documented limitation] | ATTACK FOUND |
