# Benchmark results (speed and size)

How to read this file, in simple words:

* **µs** = microsecond = one millionth of a second. 1000 µs = 1 ms.
* **median** = the middle value of all runs (not disturbed by rare slow runs).
* **p95** = 95% of runs were faster than this (shows the slow tail).
* **SN / CH / BS** = sensor node / cluster head / base station.
* **bytes** = how much data is sent over the radio. Fewer bytes = less battery used.
* Times change from run to run, depending on how busy the computer is. Compare the RATIOS, not single numbers.

Machine: Linux-7.0.0-44-generic-x86_64-with-glibc2.39, Python 3.12.3, 300 runs per measurement.

## Primitive operations

| Operation | median µs | p95 µs |
|---|---|---|
| SHA-256 hash (T_h) | 1.3 | 1.8 |
| HMAC-SHA-256 (T_mac) | 2.7 | 2.9 |
| ECC key generation r*G (T_ecm) | 37.3 | 52.6 |
| ECDH r*R (T_ecm) | 153.3 | 207.6 |
| AES-256-GCM encrypt 32 B (T_aead) | 11.6 | 17.6 |

## Old scheme: computation per step

| Step | median µs | p95 µs |
|---|---|---|
| SN: build O1 | 3.7 | 4.8 |
| CH: O1->O2 | 0.7 | 0.8 |
| BS: O2->O3 | 50.3 | 64.9 |
| CH: O3->O4 | 21.8 | 28.7 |
| SN: process O4 | 21.3 | 26.5 |
| **per entity** | SN 25.0 · CH 22.4 · BS 50.3 | |

Message sizes (payload bytes): O1 = 36, O2 = 40, O3 = 72, O4 = 40, **total = 188 B**

## Enhanced scheme: computation per step

| Step | median µs | p95 µs |
|---|---|---|
| SN: build M1 | 83.9 | 124.6 |
| CH: M1->M2 | 103.2 | 155.4 |
| BS: M2->M3 | 112.4 | 164.3 |
| CH: M3->M4 | 258.5 | 427.5 |
| SN: M4->M5 | 259.1 | 373.9 |
| CH: verify M5 | 6.7 | 11.2 |
| **per entity** | SN 342.9 · CH 368.5 · BS 112.4 | |

Message sizes (payload bytes): M1 = 113, M2 = 222, M3 = 112, M4 = 153, M5 = 48, **total = 648 B**

Registration (BS side, per node): 107.2 µs

## DoS: how much a fake request costs the base station, compared with a real one

| Case | median µs |
|---|---|
| BS rejects replayed M2 | 22.9 |
| BS rejects forged M2 | 11.9 |
| BS serves genuine M2 | 112.4 |

A forged request costs the BS 11% of a genuine one, and nothing is stored for it. This is why flooding the base station with fakes does not work.
