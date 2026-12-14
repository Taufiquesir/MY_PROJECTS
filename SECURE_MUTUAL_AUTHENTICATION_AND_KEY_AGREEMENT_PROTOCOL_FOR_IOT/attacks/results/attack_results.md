# Attack results

Each attack was run against both protocols.
**SUCCESS** means the attacker won (bad). **BLOCKED** means the protocol stopped the attack (good).
Re-create this file with `make attacks`. The detailed steps of every attack are in `attack_results.json`.

| Attack | Old scheme | Enhanced scheme |
|---|---|---|
| Replay of a recorded login (O1) | SUCCESS | BLOCKED |
| Impersonation (forge SN / CH messages) | SUCCESS | BLOCKED |
| DoS (flood BS with replayed/forged joins) | SUCCESS | BLOCKED |
| MITM (tamper data / swap keys) | SUCCESS | BLOCKED |
| Fake cluster head (no mutual auth.) | SUCCESS | BLOCKED |
| Past traffic after node capture (FS) | SUCCESS | BLOCKED |
