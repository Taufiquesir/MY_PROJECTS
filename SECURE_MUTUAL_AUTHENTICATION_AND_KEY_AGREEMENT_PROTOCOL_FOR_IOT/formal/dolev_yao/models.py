"""Symbolic models of both schemes and the security goals checked on them.

How a goal is checked
---------------------
1. The attacker watches one complete honest session (session 1) and records
   every message (Dolev-Yao: they ARE the network).
2. Optionally some long-term secrets are compromised (node capture).
3. Authentication goal: in a NEW session (fresh timestamps/nonces of the
   honest receiver), can the attacker BUILD a message the receiver would
   accept? If yes -> replay / impersonation attack.
4. Secrecy goal: can the attacker BUILD the session key?

Run:  python -m formal.dolev_yao.models
"""
from __future__ import annotations

from .checker import Knowledge, cat, dh, explain, h, senc

PUBLIC = ["SN", "CH", "CH2", "BS", "JOIN", "M1", "M2", "M3-CH", "M3-SN", "M4-CONF", "M5-CONF",
          "MAKA-SK", "MAKA-RS", "role-SN", "role-CH", "e_att"]   # e_att: the attacker's own scalar


# ======================================================================= old scheme
def old_trace():
    """Session 1 of the old scheme, as seen on the network."""
    token = h("SN", "K_SN")
    o1 = cat("JOIN", "SN", token)
    o2 = cat("CH", "SN", token)
    o3 = cat("SN", senc("K_CH", "K_SC1"), senc("K_SN", cat("K_SC1", "CH")))
    o4 = cat("CH", senc("K_SN", cat("K_SC1", "CH")))
    return [o1, o2, o3, o4]


def old_goals():
    out = []
    k = Knowledge(PUBLIC + old_trace())
    # BS accepts O2 = (ID_CH, ID_SN, H(ID_SN||K_SN)): nothing fresh in it
    out.append(("BS authenticates SN in a new session (replay)", explain(k.can_build(cat("CH", "SN", h("SN", "K_SN"))))))
    out.append(("BS authenticates CH (O2 claiming CH2)", explain(k.can_build(cat("CH2", "SN", h("SN", "K_SN"))))))
    # SN accepts any O4 = (ID_CH, E_KSN(K || ID_CH)): an old one fits
    out.append(("SN authenticates CH/BS (accepts O4)", explain(k.can_build(cat("CH", senc("K_SN", cat("K_SC1", "CH")))))))
    out.append(("Secrecy of K_SC (no compromise)", explain(k.can_build("K_SC1"))))
    k.add("K_SN")                                   # later: node captured
    out.append(("Forward secrecy of K_SC (K_SN captured later)", explain(k.can_build("K_SC1"))))
    return out


# ======================================================================= enhanced scheme
def rs(node, role):
    return h("MAKA-RS", "BS", "x_BS", node, role, dh("d_" + node))


def enhanced_session(i: int):
    """Messages of honest session i plus its session key."""
    rs_sn, rs_ch = rs("SN", "role-SN"), rs("CH", "role-CH")
    t1, t2, t3, t4 = (f"T{j}_{i}" for j in (1, 2, 3, 4))
    r_sn, r_ch = dh(f"r_sn{i}"), dh(f"r_ch{i}")
    mac1 = h(rs_sn, "M1", "SN", "CH", t1, r_sn)
    m1 = cat("SN", "CH", t1, r_sn, mac1)
    m2 = cat("CH", t2, r_ch, m1, h(rs_ch, "M2", "CH", t2, r_ch, "SN", t1, r_sn, mac1))
    a_ch = h(rs_ch, "M3-CH", "BS", "CH", "SN", r_sn, r_ch, t2, t3)
    a_sn = h(rs_sn, "M3-SN", "BS", "SN", "CH", r_sn, r_ch, t1, t3)
    m3 = cat("SN", "CH", t3, a_ch, a_sn)
    sk = h(dh(f"r_sn{i}", f"r_ch{i}"), "MAKA-SK", "SN", "CH", r_sn, r_ch, t1, t3)
    m4 = cat("CH", "SN", r_ch, t3, a_sn, t4, h(sk, "M4-CONF", "CH", "SN", t4))
    m5 = cat("SN", "CH", t4, h(sk, "M5-CONF", "SN", "CH", t4))
    times = [t1, t2, t3, t4]                       # timestamps are public
    return [m1, m2, m3, m4, m5] + times, sk


def enhanced_goals():
    out = []
    trace, sk1 = enhanced_session(1)
    # Session 2 has started: its timestamps are public (anyone can read a clock)
    # and the honest ephemeral points R_SN2 (in M1) and R_CH2 (in M2) travel in clear.
    new_t = ["T1_2", "T2_2", "T3_2", "T4_2", dh("r_sn2"), dh("r_ch2")]
    k = Knowledge(PUBLIC + trace + new_t)
    rs_sn, rs_ch = rs("SN", "role-SN"), rs("CH", "role-CH")
    att = dh("e_att")                              # attacker's own ephemeral point

    # BS accepts M1-part iff mac1 over the NEW T1 verifies (attacker picks R)
    acc_sn = h(rs_sn, "M1", "SN", "CH", "T1_2", att)
    out.append(("BS authenticates SN (new session)", explain(k.can_build(acc_sn))))
    acc_ch = h(rs_ch, "M2", "CH", "T2_2", att, "SN", "T1_2", att, acc_sn)
    out.append(("BS authenticates CH (new session)", explain(k.can_build(acc_ch))))
    # SN (honest, fresh r_sn2, T1_2) accepts M4 iff auth_SN verifies for ITS r_sn2/T1_2
    acc_m4 = h(rs_sn, "M3-SN", "BS", "SN", "CH", dh("r_sn2"), att, "T1_2", "T3_2")
    out.append(("SN authenticates CH via BS (new session)", explain(k.can_build(acc_m4))))
    acc_m3 = h(rs_ch, "M3-CH", "BS", "CH", "SN", att, dh("r_ch2"), "T2_2", "T3_2")
    out.append(("CH authenticates SN via BS (new session)", explain(k.can_build(acc_m3))))
    out.append(("Secrecy of session key SK", explain(k.can_build(sk1))))
    k.add("x_BS", "d_SN", "d_CH", rs_sn, rs_ch)    # later: EVERYTHING long-term leaks
    out.append(("Forward secrecy of SK (RS, d_i and x_BS leaked later)", explain(k.can_build(sk1))))
    # Known limitation: key-compromise impersonation. With RS_SN stolen the attacker
    # can compute auth_SN itself, so it can pose as CH/BS towards THAT sensor.
    k2 = Knowledge(PUBLIC + trace + new_t + [rs_sn])
    out.append(("KCI: RS_SN stolen -> impersonate CH to that SN [expected, documented limitation]",
                explain(k2.can_build(acc_m4))))
    return out


def main() -> list[str]:
    lines = ["# Symbolic attack-finder results (Dolev-Yao model)", "",
             "How it works, in simple words: the attacker records one full honest login, may steal some keys,",
             "and then tries to build a message that a device would accept in a NEW login, or tries to build the secret key.",
             "", "* **ATTACK FOUND**: the attacker can do it, so the goal is broken.",
             "* **SAFE**: the attacker cannot do it inside this model.",
             "", "Re-create this file with `make formal`.", "",
             "| Scheme | Goal | Result |", "|---|---|---|"]
    for scheme, goals in (("old", old_goals()), ("enhanced", enhanced_goals())):
        for g, r in goals:
            lines.append(f"| {scheme} | {g} | {r} |")
            print(f"{scheme:8} {g:<80} {r}")
    return lines


if __name__ == "__main__":
    from pathlib import Path
    lines = main()
    out = Path(__file__).with_name("results.md")
    out.write_text("\n".join(lines) + "\n")
    print(f"\nsaved {out}")
