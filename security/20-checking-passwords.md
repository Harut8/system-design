# 20 — Checking Passwords: From `==` to Argon2id

> **Prerequisites:** none. [`19-code-that-looks-secure.md`](19-code-that-looks-secure.md) §2 covers hashing in general
> **Feeds into:** [`08-passkeys-otp-and-login-flows.md`](08-passkeys-otp-and-login-flows.md), [`identity/01`](../identity/01-passwords-mfa-and-passkeys.md) (the whole login)
> **THESIS:** a password check has two jobs: say yes or no **now**, and survive the day the database is stolen. Comparing with an equals sign does the first and fails the second completely. Salt, slowness and memory each remove one advantage of the attacker,
> and **bcrypt, scrypt and Argon2id are those ideas packed into one function**.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Five reasons why an equals sign isn't enough](#1-five-reasons-why-an-equals-sign-isnt-enough)
2. [Building it up, one attack at a time](#2-building-it-up-one-attack-at-a-time)
3. [What bcrypt does, and where it ends](#3-what-bcrypt-does-and-where-it-ends)
4. [What Argon2id adds](#4-what-argon2id-adds)
5. [Reading a stored value, and what verify does](#5-reading-a-stored-value-and-what-verify-does)
6. [Which one, with which settings](#6-which-one-with-which-settings)
7. [Case studies: LinkedIn, Adobe, Ashley Madison](#7-case-studies-linkedin-adobe-ashley-madison)
8. [Code: a check with the rules built in](#8-code-a-check-with-the-rules-built-in)
9. [Moving old hashes without a reset](#9-moving-old-hashes-without-a-reset)
10. [What a good hash doesn't solve](#10-what-a-good-hash-doesnt-solve)
11. [Detecting it](#11-detecting-it)
12. [Check your own app](#12-check-your-own-app)
13. [Anti-patterns](#13-anti-patterns)
14. [Interview questions](#14-interview-questions)
15. [Sources](#sources)

---

## Start here — the whole chapter in plain words

Think of a cloakroom. You could keep a book: *"Anna's word is 'sunflower'."* Checking is easy, but whoever steals the book has every word. And people use the same word in other cloakrooms.

So you write down not the word but the *result of a recipe*. When Anna comes, you follow the recipe with the word she says and compare results. The recipe can't be run backwards.

The thief has one way left: guess words and run the recipe. So the recipe should be **annoying**:

- **A different pinch of salt for each guest.** The thief can't prepare results in advance, or guess for all guests at once.
- **It takes a while.** A quarter of a second doesn't bother Anna. For ten billion guesses it's 80 years on one computer.
- **It needs a big table.** The thief hoped to cook in ten thousand tiny kitchens at once. Now each needs a big table, and that's expensive.

Bcrypt has the salt and the time. **Argon2id** has all three. That's the whole story, and the rest are details that go wrong in practice.

---

## 1. Five reasons why an equals sign isn't enough

```python
if user.password == request.password:   # five problems in one line
```

**1. It means you store the password itself.** To compare directly, you must have it. Then every backup, every SQL injection and every curious employee has it too, along with the same person's email account.

**2. With a proper hash it's always false.** Good functions add new salt each time, so two runs differ:

```
hash twice, compare with ==: False
library check: True
```

Beginners then remove the salt "to make it work". Don't: call the library's `verify`, which reads the salt from the stored value.

**3. It stops early.** `==` compares from the left and ends at the first difference. The *time* tells how much was right:

```
steps: 1 vs 6
found by counting steps: ('4f9a1c', 93) instead of up to 16777216
```

93 tries instead of 16 million, because each position is found separately. The [lab](https://github.com/Harut8/system-design/blob/main/security/labs/passwords.py) counts steps. A real attacker must measure billionths of a second through a network, which is hard and needs very many tries.

Let's be precise here, since this is often told wrongly. For **password hashes** the danger is small: the attacker doesn't know the salt, so they can't choose which hash you compute. For **values compared directly** (API keys, webhook signatures, reset tokens) it's the real reason to use a constant-time function. Use one everywhere, as it costs nothing:

| Language | Function |
|---|---|
| Python | `hmac.compare_digest(a, b)` |
| Node.js | `crypto.timingSafeEqual(a, b)`, which throws if lengths differ, so compare hashes of both |
| Go | `subtle.ConstantTimeCompare(a, b)` |
| PHP | `hash_equals($known, $given)` |
| Java | `MessageDigest.isEqual(a, b)` |

**4. In some languages it compares something else.** PHP's `==` reads text like `0e4620…` as a number: zero times ten to some power. Two *different* passwords whose MD5 values start with `0e` and contain only digits after it are "equal":

```php
md5("240610708") == md5("QNKCDZO");    // true
md5("240610708") === md5("QNKCDZO");   // false
```

In JavaScript with a document database, `{ password: req.body.password }` isn't even a comparison of text if someone sends `{"$ne": null}`: "not empty" is true for everyone. Check that the input **is a string**.

**5. It answers faster for unknown users.** If there's no such user, there's nothing to compare, and the answer comes at once. With a slow hash the difference is *large*, tens of milliseconds, and easy to measure. It reveals who has an account. The cure is to compute against a dummy value (§8).

---

## 2. Building it up, one attack at a time

Each step answers one attack. Read the table from top to bottom:

| Stored | What the thief does | What it costs them |
|---|---|---|
| **The password** | Reads it | Nothing |
| **Encrypted** | Looks for the key, which the server needs and so has nearby | One key for everything |
| **SHA-256** | Hashes a word list *once*, looks up everybody | One computation per word for *all* users |
| **SHA-256 with salt** | Repeats the list for each user | Multiplied by the number of users, but still billions per second |
| **bcrypt** | The same, but slowly | A thousand or so per second and graphics card, instead of billions |
| **Argon2id** | The same, but every try also needs a lot of memory | Few tries fit on a card at once |

**What salt does.** Three users, two of them with the same password, and a list of four guesses:

```
same password visible without salt: True / with salt: False
work without salt: 4 / with salt: 11
```

Without salt the table also shows *who has the same password*, before any guessing. With millions of users, "times the number of users" is a lot. But salt **isn't secret**, and doesn't help a single user against a fast hash: whoever wants Anna's password simply uses Anna's salt.

**What slowness does.** Published measurements of one graphics card (RTX 4090) give about 48 billion SHA-1 per second. For bcrypt it's about 180,000 at the low test setting of cost 5. At cost 12 that's 128 times fewer, by calculation about **1,400 per second**. A factor of 30 million.

| Password | Possibilities | SHA-1, one card | bcrypt cost 12, one card |
|---|---|---|---|
| In the list of the 10,000 most common | 10⁴ | At once | 7 seconds |
| 8 random lower-case letters | 2 × 10¹¹ | 4 seconds | 4.7 years |
| 8 random characters of 95 | 6.6 × 10¹⁵ | 38 hours | 150,000 years |

Look at the first line. **No hash saves "123456".** That's why refusing known passwords belongs to the same feature (§10).

---

## 3. What bcrypt does, and where it ends

Bcrypt is from 1999 and was made for OpenBSD. Its idea: take an encryption method (Blowfish) whose *preparation* is slow, and make this preparation much slower.

```mermaid
flowchart LR
    P["Password<br/>(up to 72 bytes)"] --> K
    S["Salt<br/>16 random bytes"] --> K["Mix both into a<br/>4 KB table,<br/>2^cost times"]
    K --> E["Encrypt a fixed<br/>text 64 times"]
    E --> R["Stored value"]
```

- **The cost is an exponent.** Cost 12 means 2¹² = 4,096 rounds, and 13 is *twice* as slow. On our test machine cost 10 took 58 ms, 12 took 231 ms, and 14 took 918 ms.
- **No shortcut is known.** Each round needs the result of the one before, so a single guess can't be spread over many cores.
- **The 4 KB table** changes constantly, which was uncomfortable for graphics cards for many years. Today's chips have enough fast memory for many such tables. That's the weakness Argon2 repairs.

**Where it ends:**

| Limit | Consequence | What to do |
|---|---|---|
| **Only the first 72 bytes count** | Text after it is ignored. This hit Okta's login cache in 2024 ([chapter 08](08-passkeys-otp-and-login-flows.md) §9). Python's `bcrypt` 5 raises an error, others cut silently | Refuse longer input, or hash before (below) |
| 72 *bytes*, not characters | Some emoji take 4 bytes or more each: 18 of them fill it | Count bytes |
| **A zero byte ends the text** in some versions | Raw SHA-256 as input can contain one near the start. Then almost nothing is compared | Encode as Base64 first |
| Little memory | Special hardware is cheap | Argon2id for new systems |

If you must use bcrypt and want long passwords:

```python
def bcrypt_input(password: str, pepper: bytes) -> bytes:
    digest = hmac.new(pepper, password.encode(), hashlib.sha256).digest()
    return base64.b64encode(digest)  # 44 characters, never a zero byte
```

The key matters. With a *plain* SHA-256 before bcrypt, an attacker can test SHA-256 values from **other** leaks directly against your table, without knowing the passwords (known as *password shucking*).

---

## 4. What Argon2id adds

Argon2 won an open competition for password hashing in 2015, and is described in RFC 9106. The main idea is **memory-hardness**: the calculation fills a large block of memory, then keeps jumping around in it. Whoever wants to save memory must calculate much more.

**Why memory?** The attacker's advantage is *many small processors*. A graphics card has thousands, but they share one memory. With 19 MiB per try, a card with 24 GiB holds about 1,290 tries at once, however many processors it has. Your server does one login at a time and barely notices.

| Setting | Means | More of it |
|---|---|---|
| `m` | Memory in KiB | Hurts graphics cards and special chips most. **Raise this first** |
| `t` | Passes over the memory | Costs time, for you as well |
| `p` | Lanes calculated in parallel | Mostly 1 on web servers |

**The letters at the end** say how it jumps:

| Variant | Jumps depend on | Good against | Weaker against |
|---|---|---|---|
| Argon2**d** | The password | Graphics cards | Observers on the same machine: the memory pattern reveals something |
| Argon2**i** | Not the password | Such observers | Attackers who trade memory for computing |
| Argon2**id** | First **i**, then **d** | Both, reasonably | – |

So take **id**, and check that your library does: some have Argon2i as the default for historical reasons.

**And scrypt?** From 2009, also memory-hard, and fine if Argon2id isn't available. Many languages have it built in, for example Python's `hashlib.scrypt` and Node's `crypto.scrypt`.

---

## 5. Reading a stored value, and what verify does

```
$argon2id$v=19$m=19456,t=2,p=1$Q8YW+vQLeAGlk0Bp87ixkw$WfADtNDrbdNrBKVOfx64J5DhAmRbyjNePoR1xJb7lo0
 └ method  └ version  └ settings  └ salt                 └ result
```

```
$2b$12$mGlQDTvCko4nID0jOjJ2H.4T4mqvYdYTfUHcAK2fnSZ3BI9B9bOIi
 └ bcrypt └ cost  └ salt: the first 22 characters, then the result: 31
```

Everything needed for checking is in *one text*. That's deliberate:

1. `verify(stored, given)` reads method, settings and salt from the stored value.
2. It calculates the same way with the given password.
3. It compares both results in constant time.

So you need **no separate salt column**, and never compare yourself. And because each value carries its own settings, old and new ones live side by side. That's what makes §9 possible. Give the column room, 255 characters: a cut-off hash rejects everyone.

---

## 6. Which one, with which settings

OWASP's current recommendations, with times from *our* test machine (one core, ordinary cloud server):

| Choice | Settings | Time |
|---|---|---|
| **Argon2id** for new systems | At least m=19 MiB, t=2, p=1 | 23 ms |
| Argon2id with more memory | m=64 MiB, t=3, p=1 | 126 ms |
| **scrypt** if there's no Argon2id | N=2¹⁷, r=8, p=1 (128 MiB) | 263 ms |
| **bcrypt** if it's already there | Cost 10 or more. We'd take 12 | 231 ms |
| **PBKDF2** if FIPS is required | HMAC-SHA-256, 600,000 rounds | 77 ms |

**How to choose your own:** measure on the *production* machine, and take the strongest settings that a login peak can bear. Below 250 ms nobody notices. Calculate the memory as well:

> 50 logins at the same moment × 64 MiB = **3.2 GiB**

This is where a security setting becomes an outage. Limit how many hashes run at once (a small worker pool), and put a rate limit in front. Otherwise the login page is the cheapest way to stop your server.

In asynchronous servers, hashing blocks *everything* for these 100 ms. Run it in a thread or worker.

---

## 7. Case studies: LinkedIn, Adobe, Ashley Madison

| | LinkedIn, 2012 | Adobe, 2013 | Ashley Madison, 2015 |
|---|---|---|---|
| **Stored as** | SHA-1 without salt | **Encrypted** (Triple DES), one key for all, ECB mode | **bcrypt**, cost 12 |
| **What happened** | 6.5 million values appeared at first, about 117 million accounts in 2016. Many were cracked within hours | Same password, same encrypted text. The most common ones could be recognized by counting | Millions of bcrypt values were cracked anyway |
| **Why** | Fast, and one computation for all | Encryption has a way back, and ECB shows what's equal | See below |
| **Lesson** | Salt *and* slowness | Never encrypt passwords | **A strong hash is only as strong as its weakest copy** |

**Ashley Madison** is the most instructive case, because the visible part was right. But a second column, `loginkey`, for automatic login, contained an **MD5** value made in part from the *lower-case password*. A group of hobbyists attacked these fast values and tested the few results against bcrypt. By their own account they had over 11 million passwords within days. The code had been corrected in 2012, but the old values were never replaced.

So don't ask only "how do we store passwords?" but "**where else does something made from a password lie?**" In logs of failed logins, "remember me" tokens, old backups, analytics events, the search index, support tools?

---

## 8. Code: a check with the rules built in

From [`passwords.py`](https://github.com/Harut8/system-design/blob/main/security/labs/passwords.py), with [tests](https://github.com/Harut8/system-design/blob/main/security/labs/test_passwords.py):

```python
class Passwords:
    def __init__(self, hasher=None):
        self.hasher = hasher or PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)
        self.dummy = self.hasher.hash("nobody has this password")

    def check(self, stored: str | None, password: str) -> tuple[bool, str | None]:
        """Returns (correct, new value to store or None). `stored` is None if the user doesn't exist."""
        password = self._clean(password)
        if stored is None:
            self._verify(self.dummy, password)  # take as long as for a real user
            return False, None
        if stored.startswith("$2"):
            raw = password.encode()
            ok = len(raw) <= 72 and bcrypt.checkpw(raw, stored.encode())
            return ok, self.hash(password) if ok else None
        ok = self._verify(stored, password)
        renew = ok and self.hasher.check_needs_rehash(stored)
        return ok, self.hash(password) if renew else None
```

Lines that are easily forgotten:

| Line | Prevents |
|---|---|
| `_clean` refuses more than 1,024 characters | Megabytes of "password" that keep the server busy |
| `_clean` normalizes Unicode (NFKC) | `é` typed on a Mac and on Windows can be different bytes: a correct password is refused |
| Dummy for unknown users | Finding accounts by response time. **And it returns `False` in every case**, even if someone types the dummy's password |
| Library errors mean "no" | A damaged value must not let anyone in, nor crash |
| `check_needs_rehash` | Settings from 2016 living forever |

One imperfection to know: a user with an old bcrypt value takes a different time than the dummy. This disappears once the migration is finished.

---

## 9. Moving old hashes without a reset

You can't convert hashes, since you don't know the passwords. There are two ways, best combined:

**At login (gradual).** The password is there for a moment. If it's correct, hash it again and store it. That's `check` above. Its weakness: whoever never logs in keeps the weak hash, and those accounts are often the oldest.

**Wrapping (at once).** Calculate Argon2id *over the old value*, for everyone, tonight:

```
stored = argon2id( old_sha1_value )      marked as "wrapped sha1"
check  = argon2id_verify(stored, sha1(given))
```

Then **delete the old column, and think of the backups**. At the next login, replace the wrapped value by a direct one.

| Step | Check |
|---|---|
| 1. New registrations use Argon2id | A test on the prefix |
| 2. Wrap everything old | No row without `$argon2id$` |
| 3. Renew at login | The number of wrapped values falls each week |
| 4. After a year: expire the rest | Reset by email at the next visit |

---

## 10. What a good hash doesn't solve

A hash protects **after** a theft. At the login page, the attacker doesn't have your hashes. They have *lists from other sites*:

| Attack | Hash helps? | What helps |
|---|---|---|
| Credential stuffing: known pairs from other leaks | No | Refuse known passwords, second factor, rate limits |
| Guessing online | A little | Limits per account *and* per network |
| Phishing | No | Passkeys ([chapter 08](08-passkeys-otp-and-login-flows.md) §4) |
| Malicious script on the login page | No | [Chapter 02](02-browser-chains-to-account-takeover.md) |
| Passwords in logs | No | Remove them before logging |

**Refuse known passwords.** The service *Have I Been Pwned* answers whether a password was in a leak without learning it: you send only the first five characters of its SHA-1 value and compare the returned list yourself. Current NIST guidance agrees: check against lists, allow long passwords, and drop forced symbols and regular changes.

**Pepper** is a secret key added to all passwords and kept *outside* the database, best in a key service. If only the database is stolen, the thief can't even begin to guess. The price is that losing the key locks out everyone, and changing it needs a plan: store a key number with each value. It's worthwhile when database and application are really separated. If the key is in the same backup, it's decoration.

**Hash in the browser?** No substitute: whatever the browser sends *is* then the password, and whoever steals it can send it. TLS protects the way, the server hashes.

---

## 11. Detecting it

| Signal | For |
|---|---|
| Rows by prefix: `$argon2id$`, `$2b$`, anything else | Old values, and columns nobody remembers |
| Login time for existing and unknown users, compared weekly | Lost dummy calculation |
| Many accounts, few tries each, one network | Stuffing |
| Success rate of logins falls sharply | Stuffing: normal users mostly succeed |
| Memory or processor peaks at the login service | Overload through hashing |
| A login with a **planted** account that exists only in the database | Somebody has read your table and cracked it |

The last is a cheap canary: create a user with a weak password that appears nowhere else. If somebody logs in, the table has leaked.

---

## 12. Check your own app

**1. What's in the table?** PostgreSQL:

```sql
SELECT substring(password_hash FROM '^\$[a-z0-9]+\$(?:[^$]*\$)?') AS kind, count(*), min(length(password_hash)), max(length(password_hash))
FROM users GROUP BY 1 ORDER BY 2 DESC;
```

An empty `kind` with a length of 32, 40 or 64 is MD5, SHA-1 or SHA-256.

**2. Find comparisons made by hand:**

```bash
grep -rnE '(password|passwd|pwd|token|secret|signature|api_?key)[A-Za-z_.]* *(===?|!==?) ' src/ | grep -vE 'None|null|undefined|""' | head -40
```

**3. Measure the difference** between an existing and an unknown user on your own staging system:

```bash
for who in real-user@example.com nobody-$RANDOM@example.com; do
  for i in 1 2 3 4 5; do curl -s -o /dev/null -w "$who %{time_total}\n" -H 'Content-Type: application/json' -d "{\"email\":\"$who\",\"password\":\"wrong\"}" https://staging.example.com/login; done
done
```

**4. Try these inputs:** 73 characters where only the last is wrong, `é` in both forms, an empty text, a list instead of text, `{"$ne": null}`, and one megabyte.

**5. Look for copies.** Send a login with the password `CANARY-7731`, wrong and right, then search logs, error reports, traces and analytics for it.

**6. Play with the lab:**

```bash
.venv/bin/python passwords.py
```

**Checklist**

- [ ] Argon2id, scrypt or bcrypt through a maintained library, no comparison by hand
- [ ] Settings measured on production hardware and reviewed every year
- [ ] New settings take effect at the next login
- [ ] No old hash remains in columns, backups or tokens
- [ ] Unknown users cost the same time and get the same message
- [ ] Input must be text, has a length limit, and is normalized
- [ ] Known leaked passwords are refused
- [ ] Concurrent hashing is limited
- [ ] API keys and tokens: random, stored as a hash, compared in constant time

**Fix in this order:** passwords in clear text or logs → fast hashes (wrap tonight) → comparison by hand → limits → timing.

---

## 13. Anti-patterns

| Anti-pattern | Why it fails | Instead |
|---|---|---|
| `hash(given) == stored` with a salted hash | Always false, and people then remove the salt | `verify` |
| One salt for all, or the user name as salt | Equal passwords visible, or tables prepared for "admin" | Let the library make it |
| SHA-256 a thousand times in a loop | Still quick on graphics cards, and self-made | Argon2id |
| Encrypting passwords "to recover them" | One key opens all | Reset, never recover |
| Maximum length 16, no special characters | Suggests clear text, and blocks password managers | Allow at least 64 characters |
| `stored[:60]` in a column that's too short | Nobody can log in, or worse, a loose comparison is added | 255 characters |
| Copying cost 10 from a tutorial of 2012 | Hardware got faster | Measure, renew at login |
| Slow hash for API keys | Every request costs 100 ms, with no gain | SHA-256 of a random key |

---

## 14. Interview questions

**Q1. Why can't you check a bcrypt password by hashing the input again and comparing?**
Hashing makes a new random salt, so the result differs each time. `verify` takes salt and cost from the stored value, calculates with them, and compares in constant time.

**Q2. The salt is stored in clear text beside the hash. What's it good for?**
It isn't a secret. It forces the attacker to attack each user separately, makes prepared tables useless, and hides equal passwords. Against guessing for one user only slowness helps.

**Q3. Why is Argon2id preferred to bcrypt?**
Bcrypt needs 4 KB, so cheap chips can run many at once. Argon2id needs megabytes for each try, with adjustable memory, and has no 72-byte limit. Bcrypt with a good cost is still acceptable, so migrating is sensible but not an emergency.

**Q4. Is a timing attack on password comparison realistic?**
On salted hashes hardly, because the attacker can't steer the calculated value. For directly compared tokens and signatures it's plausible. The easier timing leak at login is the missing calculation for unknown users. I'd fix all three, starting with the last.

**Q5. You inherit ten million unsalted SHA-1 passwords. What's your plan?**
Tonight, wrap all in Argon2id and delete the old values, backups included as far as possible. Replace with direct Argon2id at login. After a period expire what's left. Meanwhile refuse leaked passwords, offer passkeys, and check whether the table may already have left the house.

**Q6. After switching to Argon2id with 256 MiB, the login service dies every Monday morning. Why?**
Memory times concurrent logins. Forty at once are 10 GiB. Limit concurrency with a queue, lower memory to what the peak allows, and set rate limits. Attackers could trigger the same on purpose.

---

## Sources

Times are from our own test machine. The rates for bcrypt at cost 12 are calculated from published values at cost 5, and the table in §2 from those rates.

- [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) and [Authentication Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
- [RFC 9106: Argon2](https://www.rfc-editor.org/rfc/rfc9106), [RFC 7914: scrypt](https://www.rfc-editor.org/rfc/rfc7914)
- [A Future-Adaptable Password Scheme (bcrypt), USENIX 1999](https://www.usenix.org/legacy/events/usenix99/provos/provos_html/)
- [NIST SP 800-63B-4](https://pages.nist.gov/800-63-4/sp800-63b.html)
- [Have I Been Pwned: Pwned Passwords API](https://haveibeenpwned.com/API/v3#PwnedPasswords)
- LinkedIn: [Krebs on Security, 2016](https://krebsonsecurity.com/2016/05/as-scope-of-2012-breach-expands-linkedin-to-again-reset-passwords-for-some-users/)
- Adobe: [CSO Online](https://www.csoonline.com/article/540070/network-security-adobe-confirms-stolen-passwords-were-encrypted-not-hashed.html)
- Ashley Madison: [The Register, 2015](https://www.theregister.com/2015/09/11/cracktivists_pop_bland_ashley_madison_passwords_call_for_salt/), [CSO Online](https://www.csoonline.com/article/552739/ashley-madison-coding-blunder-made-over-11-million-passwords-easy-to-crack.html). The number is the group's own claim
- Speeds: [OpenBenchmarking, RTX 4090](https://openbenchmarking.org/result/2401239-NE-HASHCATBE59&grs&export=html) for SHA-1, [bcrypt benchmark table, 2026](https://tutorials.technology/tutorials/hashcat-bcrypt-benchmark-rtx-4090-5090-2026.html). Both read as search summaries
