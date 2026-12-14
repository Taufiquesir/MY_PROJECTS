# Reading list

This folder holds the papers and standards behind this project. Here is what is in the folder and what is not.

**Why some files are missing:**

- **Paid paper (IEEE).** Download it from IEEE Xplore on the IIIT Hyderabad network or VPN.
- **Free paper on ePrint.** The ePrint website asks "are you human?" before a PDF. A script cannot pass this. Open the link in a normal browser and save the PDF here with the file name shown.

## 1. The two main papers

| # | Paper | Status | Why it matters |
|---|---|---|---|
| P1 | Xiao, Li, Huang, Yu, Susilo. **"Attribute-Based Hierarchical Access Control With Extendable Policy."** IEEE TIFS 17:1868-1883, 2022. DOI [10.1109/TIFS.2022.3173412](https://doi.org/10.1109/TIFS.2022.3173412) | Read in full. Kept **only on my computer** as `P1_Xiao_et_al_2022_EH-CP-ABE.pdf`. It is IEEE copyright, so git ignores it and it is not on GitHub. | **The paper this project builds** (EH-CP-ABE). |
| P2 | Wang, Zhou, Liu, Yu, Chen, Xie. **"An Efficient File Hierarchy Attribute-Based Encryption Scheme in Cloud Computing."** IEEE TIFS 11(6):1265-1277, 2016. DOI [10.1109/TIFS.2016.2523941](https://doi.org/10.1109/TIFS.2016.2523941) | Paid. Not here. | FH-CP-ABE, the older scheme that EH-CP-ABE improves. It introduced the "transport node". |

**Abstract of P1:** Attribute-based encryption gives one-to-many fine-grained access control in the cloud. But many schemes have fixed access rules that cannot change. This paper builds EH-CP-ABE. Files that have a hierarchy are encrypted together. The rule can be extended from outside or inside, so new hierarchical data can be added without changing old ciphertext, or with only a small update. The scheme is IND-CCA secure in the random oracle model, based on the bilinear Diffie-Hellman assumption. The authors also tested its speed.

**Abstract of P2:** Shared files often have levels, for example in hospitals and the military. This paper puts the rules of all levels into one rule and encrypts all the files with it. The attribute parts of the ciphertext are shared by the files, so both storage and encryption time are saved. The gain grows as the number of files grows.

**Paper and code.** The full comparison is in [`../DESIGN.md`](../DESIGN.md), section 6.

## 2. Basic reading (read in this order)

| # | Reference | Status | Read it for |
|---|---|---|---|
| 10 | Menezes, *An Introduction to Pairing-Based Cryptography* | in folder: `10_Menezes_Intro_to_Pairing_Based_Cryptography.pdf` | What a pairing is. Start here. |
| 15 | Beimel, *Secret-Sharing Schemes: A Survey*, 2011 | in folder: `15_Beimel_2011_Secret_Sharing_Survey.pdf` | Shamir secret sharing, threshold rules. |
| 03 | Bethencourt, Sahai, Waters, *Ciphertext-Policy Attribute-Based Encryption*, 2007 (**BSW07**) | in folder: `03_Bethencourt_Sahai_Waters_2007_CP-ABE_BSW07.pdf` | **The main CP-ABE method** (section 4.2). |
| 01 | Sahai, Waters, *Fuzzy Identity-Based Encryption*, 2005 | download: <https://eprint.iacr.org/2004/086.pdf> | Where ABE began. |
| 02 | Goyal, Pandey, Sahai, Waters, *Attribute-Based Encryption for Fine-Grained Access Control of Encrypted Data*, 2006 | download: <https://eprint.iacr.org/2006/309.pdf> | KP-ABE and access trees. |
| 04 | Waters, *Ciphertext-Policy ABE: An Expressive, Efficient, and Provably Secure Realization*, 2011 | download: <https://eprint.iacr.org/2008/290.pdf> | CP-ABE with a matrix instead of a tree. |
| 05 | Boneh, Franklin, *Identity-Based Encryption from the Weil Pairing*, 2001 | download: <https://eprint.iacr.org/2001/090.pdf> | The first useful pairing scheme. |
| 06 | Hofheinz, Hovelmanns, Kiltz, *A Modular Analysis of the Fujisaki-Okamoto Transformation*, 2017 | download: <https://eprint.iacr.org/2017/604.pdf> | How a weak scheme becomes CCA secure. |
| 07 | Sahai, Seyalioglu, Waters, *Dynamic Credentials and Ciphertext Delegation for ABE*, 2012 | download: <https://eprint.iacr.org/2012/437.pdf> | Changing a ciphertext's rule. |
| 08 | Rouselakis, Waters, *Practical Constructions and New Proof Methods for Large Universe ABE*, 2013 | download: <https://eprint.iacr.org/2012/583.pdf> | Any string as an attribute. |
| 09 | Akinyele et al., *Charm: A Framework for Rapidly Prototyping Cryptosystems*, 2013 | download: <https://eprint.iacr.org/2011/617.pdf> | The library the plan suggested. This project uses arkworks instead. |
| 16 | Galbraith, Paterson, Smart, *Pairings for Cryptographers*, 2008 | download: <https://eprint.iacr.org/2006/165.pdf> | Pairing types 1, 2 and 3. |

## 3. Standards used in the code

| # | Standard | Status | Used for |
|---|---|---|---|
| 12 | NIST SP 800-38D (GCM) | in folder | AES-256-GCM: locks files and file keys |
| 13 | RFC 5869 (HKDF) | in folder | turns a pairing value into a 256-bit key |
| 14 | RFC 9380 (hash to curve) | in folder | turns an attribute name into a curve point |
| 11 | NIST SP 800-162 (ABAC guide) | in folder | how ABAC is done in industry |

## 4. Suggested order for a beginner

1. Menezes (10), sections 1 to 3: pairings.
2. Beimel (15), sections 1 to 3: secret sharing.
3. BSW07 (03), sections 1, 3, 4: the whole CP-ABE scheme. Try the decryption formula by hand.
4. [`../../IMPLEMENTATION_NOTES_FOR_BEGINNERS.md`](../../IMPLEMENTATION_NOTES_FOR_BEGINNERS.md)
5. P1, section IV, next to [`../DESIGN.md`](../DESIGN.md) section 6.
6. P2, if you want the history of transport nodes.
