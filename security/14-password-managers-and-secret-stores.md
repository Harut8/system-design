# 14 — Password Managers and Secret Stores

> **Prerequisites:** [`08-passkeys-otp-and-login-flows.md`](08-passkeys-otp-and-login-flows.md), [`09-identity-and-saas-chains.md`](09-identity-and-saas-chains.md)
> **Feeds into:** [`12-breaking-the-chain.md`](12-breaking-the-chain.md) (response order)
> **THESIS:** a store of secrets is only as strong as **the place where it is open**: an engineer's laptop, a backup, a build pipeline, a browser page, a developer's configuration file. Encryption decides what the thief of the *store* gets.
> It does nothing for the machine that holds the key.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Five places where a vault is open](#1-five-places-where-a-vault-is-open)
2. [Case study: LastPass, 2022](#2-case-study-lastpass-2022)
3. [Case study: 1Password, November 2026](#3-case-study-1password-november-2026)
4. [Case study: Bitwarden's command-line tool, April 2026](#4-case-study-bitwardens-command-line-tool-april-2026)
5. [What "zero knowledge" promises, and what a study found](#5-what-zero-knowledge-promises-and-what-a-study-found)
6. [The page around the password field](#6-the-page-around-the-password-field)
7. [Secrets outside any vault: Coupang and Zeabur](#7-secrets-outside-any-vault-coupang-and-zeabur)
8. [Breaking the chain](#8-breaking-the-chain)
9. [Detecting it](#9-detecting-it)
10. [Check your own app](#10-check-your-own-app)
11. [Anti-patterns](#11-anti-patterns)
12. [Interview questions](#12-interview-questions)
13. [Sources](#sources)

---

## Start here — the whole chapter in plain words

You put your valuables in a safe. Nobody breaks the steel. Instead:

- they watch you type the combination at home,
- they take the *copy* of the safe stored at the warehouse, and try combinations there for years,
- they get a job at the factory that ships updates for the safe,
- they hang a picture over the safe with a hole exactly where the button is.

Password managers are still a good idea, and nothing in this chapter is a reason to go back to reused passwords. In all three product incidents below, the companies report no evidence that vault contents were decrypted through the product's own servers.
But the incidents show **where to look**, and your own company has a store of secrets with the same five weak places.

---

## 1. Five places where a vault is open

| Place | Example here | In your company |
|---|---|---|
| The device where it's unlocked | LastPass engineer's home computer | Every developer laptop |
| The backup | LastPass vault backups in cloud storage | Database dumps with encrypted columns, plus the key in the same account |
| The path that ships the code | 1Password's backend, Bitwarden's npm package | Your CI pipeline |
| The page or process that receives the secret | Extension clickjacking | Environment variables of a running service |
| The copy nobody counted | Coupang's signing key on a developer machine | `.env` files, old laptops, chat messages |

---

## 2. Case study: LastPass, 2022

Two incidents, one after the other. The first looked contained.

| Link | Detail |
|---|---|
| 1 | August: a developer's laptop is compromised. Source code and technical documents are taken, with some company credentials inside, in part encrypted |
| 2 | The decryption keys for the rest are held by only **four senior engineers** |
| 3 | One of them is attacked at home: a **vulnerable media application** on a personal computer gives code execution |
| 4 | A keylogger records the master password **after** the engineer passes MFA |
| 5 | The corporate vault gives the keys to backups in cloud storage |
| 6 | Customer vault backups are copied. Passwords are encrypted. **Website addresses are not** |

The UK regulator fined LastPass UK £1,228,283 (notice dated 20 November 2025, reduced from a proposed £2.7 million). Among its findings: employees could link their personal and business accounts, so one master password opened both. The regulator found no evidence that customer passwords were decrypted. Independent researchers have linked later cryptocurrency thefts to
vaults with weak master passwords, and LastPass says there is no conclusive evidence.

**What to take from it**

- **A stolen backup never expires.** The attacker can guess offline for years. The only protection is what was true on the day of the copy: the master password's strength and the hash's cost. A later improvement doesn't reach the copy.
- **Unencrypted metadata is a target list.** Site addresses tell the thief which vaults are worth the effort.
- **Closing incident one didn't close it.** What the attacker had learned in the first led to the second. Ask after each incident: *what does this person now know, and which person is next?*
- **Four people is a short list, not a small risk.** Rare access makes the holders worth attacking individually.

---

## 3. Case study: 1Password, November 2026

1Password's root-cause post of 17 December 2026 describes this chain:

| Link | Detail |
|---|---|
| 1 | 14 November: a **fake recruiter** gives a developer a live coding challenge, on their *personal* computer |
| 2 | From there, an existing **SSH connection** leads to the developer's work computer |
| 3 | The GitHub command-line tool's OAuth token is taken from it |
| 4 | 17 November: with that token, source repositories are downloaded |
| 5 | Malicious code is pushed, and **the normal release process deploys it** to a production backend service |
| 6 | The service copies account records of some US customers: names, email addresses and similar |

By the company's account, the malicious version was live for 24 minutes, no vault contents or keys were reachable, and no released app was affected. Reports of the exact timing of the rollback differ.

Compare it with LastPass. In both, a **personal computer** was one step from the work machine. In both, the attacker needed no flaw in the cryptography. The difference is link 6: with 1Password's design, control of a backend service gave account data and **not** a copy of vaults with everything the attacker needs to open them.
A good design limited the last step after several earlier ones failed.

Links 3 to 5 deserve your attention because you probably have them too:

- A command-line token on a laptop is a long-lived password in a file.
- If the same token can **push** and the push **deploys**, one stolen file is production access. Required review by a second person would have needed a second compromise.
- A fake interview or a prepared repository is now a common first step: see also Binance and KelpDAO in [chapter 13](13-money-banks-payments-and-crypto.md) §6. **Unknown code doesn't run on a machine that can reach work.**

---

## 4. Case study: Bitwarden's command-line tool, April 2026

On 22 April 2026, version 2026.4.0 of `@bitwarden/cli` on npm was malicious for about 90 minutes. Bitwarden states that its codebase and vault data weren't affected; the npm *delivery path* was. It was part of a wider campaign linked to compromised Checkmarx tooling. One forum moderator put the number of downloads at 334.

The payload collected cloud credentials, SSH keys and tokens from developer machines and build servers, and looked for AI assistant configuration.

Note who installs a password manager's CLI on a build server: **somebody who fetches secrets with it.** The package had a small audience, and exactly the right one. The defenses are those of [chapter 06](06-ci-cd-and-package-supply-chain.md): a waiting period for new versions would have skipped a 90-minute window completely.

---

## 5. What "zero knowledge" promises, and what a study found

Vendors say: *even if our servers are hacked, we can't read your vault.* Researchers from ETH Zurich and USI tested that sentence in a paper at USENIX Security 2026. They assumed a **fully malicious server** and looked at what it could make the client do. They describe 12 attacks on Bitwarden, 7 on LastPass and 6 on Dashlane. Results range from
changed entries to the compromise of all vaults in an organization.

The causes fall into four groups, and each is a lesson for anyone who builds "end-to-end encrypted" features:

| Group | Mechanism | General lesson |
|---|---|---|
| Account recovery and key escrow | The client encrypts a key for an organization's public key, **which the server delivers**. A malicious server delivers its own | Encryption to an unauthenticated key protects against nobody |
| Item-level encryption | Fields are encrypted separately without binding them to their place, so the server can swap them | Bind context: item, field, version (*associated data*) |
| Sharing | The same key problem between users | Verify keys through another channel |
| Backwards compatibility | The server tells a client to use an old scheme or a **low iteration count** | The client sets minimums; the server can't lower them |

**Keep it in proportion.** An attacker first needs full control of the vendor's servers, no use in the wild is known, and vendors have fixed part of it (Dashlane removed old cryptography in November 2025; Bitwarden reported fixes and accepted some points as design decisions). Section 3 shows, though, that code running on a vendor's backend isn't a purely theoretical assumption.

---

## 6. The page around the password field

At DEF CON 33 in August 2025, a researcher showed *DOM-based clickjacking* against browser extensions. The extension draws its "fill in?" menu into the web page. A malicious page can make that menu **invisible and place it under a button the visitor wants to click**, such as a cookie banner. One click fills the data into the attacker's form.

All 11 managers tested were vulnerable to at least one variant at the time. Several have been fixed (Bitwarden in 2025.8.0). Check the current state of yours.

An important detail limits the damage: managers fill a login only on the domain it belongs to. Passwords therefore need a hole on *that* site, such as XSS or a hijacked subdomain ([chapter 02](02-browser-chains-to-account-takeover.md)). Cards and addresses aren't bound to a domain, so any page would do.

For your own application, the lesson is general: **anything you draw inside someone else's page can be restyled by that page.** Put confirmations in a window or frame you control.

---

## 7. Secrets outside any vault: Coupang and Zeabur

**Coupang, 2025.** South Korea's joint investigation (February 2026) confirmed 33.67 million leaked user records. The investigators say a former employee who had worked on the login system had taken a **signing key**. With it, they could issue valid login tokens for any customer, for months. Two failures stand out:

- The company's own rules said signing keys belong only in the key management system. **In practice they were on developer computers too.**
- When the person left, their access ended and the *key* stayed valid.

The data protection regulator later imposed a fine reported at 624.7 billion won (about $409 million). Coupang disputes parts of the findings.

**Zeabur, 2026.** The hosting platform's preliminary report on its October breach names the root cause plainly: long-lived admin credentials, **stored in plaintext in a private configuration repository** and usable from the public internet. It was the second breach in two months. BleepingComputer reported about 3.2 million customer environment variables affected, and that the company is shutting down.

*Private* describes who may read a repository today. It isn't encryption. And a platform that stores customers' environment variables stores their database passwords and API keys: **one breach there is a breach at every customer.**

---

## 8. Breaking the chain

| Control | Breaks |
|---|---|
| **Personal computers have no path to work**: no SSH, no shared vault, no synced browser profile | LastPass, 1Password |
| **A push can't reach production without a second person** | 1Password |
| **Signing keys can be used but not read** (KMS or HSM), so there is no file to take | Coupang |
| **Rotate every secret a leaver could read**, not only their accounts | Coupang |
| Short-lived credentials issued to workloads, instead of stored ones | Zeabur, Bitwarden CLI |
| Backups in another account, with keys in a third place | LastPass |
| High hashing cost, raised on next login, and minimums enforced by the client | LastPass, the ETH study |
| Release age for packages | Bitwarden CLI |

**For your own accounts:** use a password manager, with a long unique master password and a passkey or hardware key. Remove passwords you replaced with passkeys. Turn off automatic filling without a click. Keep recovery codes for your most important accounts, and seed phrases for wallets, **outside** the manager.

---

## 9. Detecting it

| Signal | Note |
|---|---|
| Many secrets read by one identity in a short time | Set a baseline: a service reads *its* five, over and over |
| Secret read by a person at an unusual time or place | People should rarely read production secrets |
| **A valid token that your login service never issued** | The only sign in a case like Coupang. Log an ID for each issued token and compare |
| Mass clone of repositories by one token | Link 4 at 1Password, also at GitHub ([chapter 06](06-ci-cd-and-package-supply-chain.md) §6) |
| Deployment without a linked review | Link 5 |
| A canary secret in the vault is used | [Chapter 12](12-breaking-the-chain.md) §5 |

---

## 10. Check your own app

**1. Where are your secrets, really?** The gap between the rule and the practice was Coupang's finding. Measure it:

```bash
# In a repository, including its history. Prints file and line, not the value.
gitleaks git --redact .
```

```bash
# On your own machine: files that hold credentials for tools
ls -l ~/.aws/credentials ~/.npmrc ~/.pypirc ~/.docker/config.json ~/.config/gh/hosts.yml ~/.kube/config 2>/dev/null
```

Each file in the second list is what a malicious package reads first.

**2. The token-signing key.** Three questions: who can read it, when was it last changed, and *can you change it today without logging everyone out*? If the last answer is no, support two keys at once now (`kid` in the header; see [`identity/03`](../identity/03-jwt-jose-and-signing-keys.md)).

**3. Encrypted columns.** Does the database backup sit in the same account as the key? Then encryption protects against a lost disk and nothing else.

**4. The leaver test.** Pick a colleague who left in the past year. List what they could *read*. What has been changed since?

**5. Checklist**

- [ ] Signing keys live in KMS or an HSM, and no person can export them
- [ ] A process exists for rotating each secret, and it has been used
- [ ] Offboarding includes rotation, not only disabling accounts
- [ ] Production deploys need review by a second person, including for administrators
- [ ] Personal devices have no SSH or VPN route to work systems
- [ ] Secrets in your product are write-only: customers can replace them and nobody can read them back
- [ ] Client-side encryption authenticates public keys and binds each value to its context
- [ ] If you store customers' secrets, you could notify and guide them all within a day

**Fix in this order:** required review before deploy → signing key into KMS → scan and rotate what's found → offboarding with rotation.

---

## 11. Anti-patterns

| Anti-pattern | Why it fails | Instead |
|---|---|---|
| "The repository is private" | One token reads everything | No secrets in repositories |
| "It's encrypted" with the key next to it | Whoever reads one reads both | Separate accounts and permissions |
| Disabling a leaver's account and stopping there | They may have copied shared keys | Rotate what they could read |
| "Only four people have access" | Four targets | No standing access; request, approve, expire |
| Raising the hash cost only for new users | Old accounts stay weak, and copies are forever | Upgrade at next login |
| Settings from the server decide the crypto | A malicious server lowers them | Minimums in the client |
| Going back to reused passwords after reading this | Much worse | Keep the manager, harden the device |

---

## 12. Interview questions

**Q1. A password manager's encrypted vaults were stolen. Does changing the master password help?**
Not for the stolen copy: it stays encrypted with the old one. Change the passwords *inside* the vault, most valuable first. The new master password protects only future copies.

**Q2. A former employee has the key that signs your session tokens. What do you do, in which order?**
Introduce a new key and sign with it, then stop accepting the old one, which ends all sessions signed with it. Then look for tokens your service never issued. Then make sure that keys can't be exported. Disabling the person's account changes nothing here.

**Q3. Why isn't "the server only sees ciphertext" enough for end-to-end encryption?**
The server also delivers public keys, parameters and often the client's code. If the client doesn't authenticate keys, bind context and enforce minimums, a malicious server can make it encrypt to the wrong party or use weak settings.

**Q4. The attacker had a developer's GitHub token. Which two settings decide whether that becomes a production breach?**
Whether a push can be merged without another person's review, and whether a merge deploys without a further gate. Token lifetime and scope come next.

**Q5. A build job needs one secret. What is wrong with giving it access to the whole vault?**
Everything that runs in the job, including dependencies, gets the same access. Give it an identity that can read that one secret, for a short time.

---

## Sources

- LastPass: [ICO penalty notice (PDF)](https://ico.org.uk/media2/xfbl1uaa/lastpass-uk-ltd-penalty-notice.pdf), [ICO announcement](https://ico.org.uk/about-the-ico/media-centre/news-and-blogs/2025/12/password-manager-provider-fined), [overview](https://en.wikipedia.org/wiki/2022_LastPass_data_breach)
- 1Password: [root cause and remediation](https://1password.com/blog/security-incident-root-cause-remediation-nov-2026), [first update](https://1password.com/blog/update-on-nov-2026-security-incident)
- Bitwarden CLI: [company statement](https://community.bitwarden.com/t/bitwarden-statement-on-checkmarx-supply-chain-incident/96127), [Palo Alto Networks](https://www.paloaltonetworks.com/blog/cloud-security/bitwardencli-supply-chain-attack/)
- [Zero Knowledge (About) Encryption](https://eprint.iacr.org/2026/058) (USENIX Security 2026), [coverage with vendor responses](https://thehackernews.com/2026/02/study-uncovers-25-password-recovery.html), [1Password's review](https://1password.com/blog/eth-zurich-zero-knowledge-malicious-server-review)
- Extension clickjacking: [The Hacker News](https://thehackernews.com/2025/08/dom-based-extension-clickjacking.html)
- Coupang: [Korea Times on the findings](https://www.koreatimes.co.kr/business/companies/20260210/korean-govt-confirms-3367-mil-user-records-leaked-in-coupang-breach), [Seoul Economic Daily](https://en.sedaily.com/news/2026/02/11/ex-employee-stole-signing-keys-tested-attack-before-massive), [The Record on the fine](https://therecord.media/south-korea-data-breach-record-fine-coupang)
- Zeabur: [preliminary report](https://zeabur.com/blogs/october-2026-security-incident), [BleepingComputer](https://www.bleepingcomputer.com/news/security/zeabur-shutting-down-after-second-security-breach-in-two-months/)
