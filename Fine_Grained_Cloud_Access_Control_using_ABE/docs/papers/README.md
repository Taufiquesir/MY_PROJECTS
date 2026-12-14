# Reading list (papers, standards, and where to get them)

This folder holds the research papers and standards this project is built on.
Files marked **✅ in folder** were downloaded on 2026-12-14. The others are
**not** here, for one of two reasons:

* **🔒 Paywalled:** the paper is closed access (IEEE). Download it from IEEE Xplore while on the
  IIIT Hyderabad network or VPN.
* **🌐 Download manually:** the paper is free on the IACR ePrint archive, but ePrint puts a
  "verify you are human" browser check in front of its PDFs, so a script cannot fetch them.
  Open the link in a normal browser and save the PDF here using the file name shown.

## 1. The two papers this project implements

| # | Paper | Status | Why it matters here |
|---|-------|--------|---------------------|
| P1 | M. Xiao, H. Li, Q. Huang, S. Yu, W. Susilo, **"Attribute-Based Hierarchical Access Control With Extendable Policy"**, *IEEE TIFS* 17:1868–1883, 2022. DOI [10.1109/TIFS.2022.3173412](https://doi.org/10.1109/TIFS.2022.3173412) | 🔒 Paywalled | **The target paper (EH-CP-ABE).** Hierarchical encryption plus external and internal extension of the policy. |
| P2 | S. Wang, J. Zhou, J. K. Liu, J. Yu, J. Chen, W. Xie, **"An Efficient File Hierarchy Attribute-Based Encryption Scheme in Cloud Computing"**, *IEEE TIFS* 11(6):1265–1277, 2016. DOI [10.1109/TIFS.2016.2523941](https://doi.org/10.1109/TIFS.2016.2523941) | 🔒 Paywalled | **FH-CP-ABE**, the scheme EH-CP-ABE extends. Introduces the *integrated access tree* with *transport nodes*. |

Save them as `P1_Xiao_et_al_2022_EH-CP-ABE.pdf` and `P2_Wang_et_al_2016_FH-CP-ABE.pdf`.

### Official abstract of P1 (EH-CP-ABE)

> Attribute-based encryption scheme is a promising mechanism to realize one-to-many fine-grained
> access control which strengthens the security in cloud computing. However, massive amounts of
> data and various data sharing requirements bring great challenges to the complex but isolated
> and fixed access structures in most of the existing attribute-based encryption schemes. In this
> paper, we propose an attribute-based hierarchical encryption scheme with extendable policy,
> called Extendable Hierarchical Ciphertext-Policy Attribute-Based Encryption (EH-CP-ABE), to
> improve the data sharing efficiency and security simultaneously. The scheme realizes the
> function of hierarchical encryption, in which, data with hierarchical access control
> relationships could be encrypted together flexibly to improve the efficiency. The scheme also
> achieves external and internal extension of the access structure to further encrypt newly added
> hierarchical data without updating the original ciphertexts or with only a minor update
> depending on the data sharing requirements, which simplifies the encryption process and greatly
> reduces the computation overhead. We formally prove the security of the scheme is IND-CCA secure
> in the random oracle model based on bilinear Diffie-Hellman assumption, and we also implement
> our scheme to demonstrate its efficiency and practicality.

### Official abstract of P2 (FH-CP-ABE)

> Ciphertext-policy attribute-based encryption (CP-ABE) has been a preferred encryption technology
> to solve the challenging problem of secure data sharing in cloud computing. The shared data
> files generally have the characteristic of multilevel hierarchy, particularly in the area of
> healthcare and the military. However, the hierarchy structure of shared files has not been
> explored in CP-ABE. In this paper, an efficient file hierarchy attribute-based encryption scheme
> is proposed in cloud computing. The layered access structures are integrated into a single
> access structure, and then, the hierarchical files are encrypted with the integrated access
> structure. The ciphertext components related to attributes could be shared by the files.
> Therefore, both ciphertext storage and time cost of encryption are saved. Moreover, the proposed
> scheme is proved to be secure under the standard assumption. Experimental simulation shows that
> the proposed scheme is highly efficient in terms of encryption and decryption. With the number of
> the files increasing, the advantages of our scheme become more and more conspicuous.

> **Honesty note.** Both full texts were unavailable while this code was written. The
> implementation follows everything the two abstracts confirm, plus the published BSW07
> construction (file 03) that FH-CP-ABE is built on. Where the exact equations of P1 were unknown,
> the design choices are written down and justified in [`../DESIGN.md`](../DESIGN.md) §6. When you
> get P1, compare it with that section and adjust.

## 2. Foundations (read in this order)

| # | Reference | Status | Read it for |
|---|-----------|--------|-------------|
| 10 | A. Menezes, *An Introduction to Pairing-Based Cryptography* | ✅ `10_Menezes_Intro_to_Pairing_Based_Cryptography.pdf` | What a bilinear pairing is, and the BDH problem. Start here. |
| 15 | A. Beimel, *Secret-Sharing Schemes: A Survey*, 2011 | ✅ `15_Beimel_2011_Secret_Sharing_Survey.pdf` | Shamir secret sharing, threshold and monotone access structures, LSSS. |
| 03 | J. Bethencourt, A. Sahai, B. Waters, **"Ciphertext-Policy Attribute-Based Encryption"**, IEEE S&P 2007 (**BSW07**) | ✅ `03_Bethencourt_Sahai_Waters_2007_CP-ABE_BSW07.pdf` | **The core CP-ABE construction** (§4.2) that both FH-CP-ABE and our baseline use. |
| 01 | A. Sahai, B. Waters, "Fuzzy Identity-Based Encryption", Eurocrypt 2005 | 🌐 <https://eprint.iacr.org/2004/086.pdf> | Where ABE started; the idea of per-user randomness against collusion. |
| 02 | V. Goyal, O. Pandey, A. Sahai, B. Waters, "Attribute-Based Encryption for Fine-Grained Access Control of Encrypted Data", CCS 2006 | 🌐 <https://eprint.iacr.org/2006/309.pdf> | KP-ABE, access trees, and `DecryptNode`. Compare it with CP-ABE. |
| 04 | B. Waters, "Ciphertext-Policy ABE: An Expressive, Efficient, and Provably Secure Realization", PKC 2011 | 🌐 <https://eprint.iacr.org/2008/290.pdf> | CP-ABE with an LSSS matrix instead of a tree. |
| 05 | D. Boneh, M. Franklin, "Identity-Based Encryption from the Weil Pairing", Crypto 2001 | 🌐 <https://eprint.iacr.org/2001/090.pdf> | First practical pairing-based scheme; the BDH assumption; the FO transform used for CCA. |
| 06 | D. Hofheinz, K. Hövelmanns, E. Kiltz, "A Modular Analysis of the Fujisaki-Okamoto Transformation", TCC 2017 | 🌐 <https://eprint.iacr.org/2017/604.pdf> | How CPA-secure schemes become IND-CCA secure in the random oracle model. |
| 07 | A. Sahai, H. Seyalioglu, B. Waters, "Dynamic Credentials and Ciphertext Delegation for ABE", Crypto 2012 | 🌐 <https://eprint.iacr.org/2012/437.pdf> | Updating a ciphertext's policy without decrypting it. Closest related idea to "extension". |
| 08 | Y. Rouselakis, B. Waters, "Practical Constructions and New Proof Methods for Large Universe ABE", CCS 2013 | 🌐 <https://eprint.iacr.org/2012/583.pdf> | Large attribute universes, where any string can be an attribute (hashed to the group). |
| 09 | J. A. Akinyele et al., "Charm: A Framework for Rapidly Prototyping Cryptosystems", 2013 | 🌐 <https://eprint.iacr.org/2011/617.pdf> | The library the project plan suggested; see why we use arkworks instead in the main README. |
| 16 | S. Galbraith, K. Paterson, N. Smart, "Pairings for Cryptographers", 2008 | 🌐 <https://eprint.iacr.org/2006/165.pdf> | Type-1, Type-2 and Type-3 pairings, and why our scheme uses G1 and G2 carefully. |

## 3. Standards used by the implementation

| # | Standard | Status | Used for |
|---|----------|--------|----------|
| 12 | NIST SP 800-38D, *GCM and GMAC* | ✅ `12_NIST_SP800-38D_AES-GCM.pdf` | AES-256-GCM: encrypts the file contents and wraps the per-level data keys. |
| 13 | RFC 5869, *HKDF* | ✅ `13_RFC5869_HKDF.txt` | Turning a pairing value into a 256-bit AES key. |
| 14 | RFC 9380, *Hashing to Elliptic Curves* | ✅ `14_RFC9380_Hash_to_Curve.txt` | `H(attribute)`: mapping attribute strings to points in G2 (the random oracle). |
| 11 | NIST SP 800-162, *Guide to Attribute Based Access Control (ABAC)* | ✅ `11_NIST_SP800-162_ABAC_Guide.pdf` | How ABAC is done in industry (JumpCloud-style IAM), to compare with cryptographic enforcement. |

## 4. Suggested reading path for a beginner

1. Menezes (10), §1–3: pairings in one afternoon.
2. Beimel (15), §1–3: Shamir secret sharing and threshold gates.
3. BSW07 (03), §1, §3, §4: the full CP-ABE scheme. **Re-derive the decryption equation by hand.**
4. This repo's [`../../IMPLEMENTATION_NOTES_FOR_BEGINNERS.md`](../../IMPLEMENTATION_NOTES_FOR_BEGINNERS.md).
5. P2, then P1, once you have them through the IIIT network.
