# 25 — Files and Documents: Upload, Unpack, Convert, Download

> **Prerequisites:** [`01-ssrf-to-cloud-account-takeover.md`](01-ssrf-to-cloud-account-takeover.md)
> **Feeds into:** [`05-code-execution-and-what-it-leaves-behind.md`](05-code-execution-and-what-it-leaves-behind.md), [`07-container-to-cluster-to-cloud.md`](07-container-to-cluster-to-cloud.md)
> **THESIS:** a file from a stranger is a **program for whatever opens it**, and your server opens it with a dozen large old libraries to make a thumbnail, a preview or a search text. You can't recognize every bad file. You can decide *where* it's opened, and make sure there's nothing worth taking there.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Upload: from picture to web shell](#1-upload-from-picture-to-web-shell)
2. [Parsers: GitLab, Flickr and a PDF](#2-parsers-gitlab-flickr-and-a-pdf)
3. [Archives: names that climb, files that grow](#3-archives-names-that-climb-files-that-grow)
4. [Making PDFs: a browser inside your network](#4-making-pdfs-a-browser-inside-your-network)
5. [Download: the right file, for the right person, as a file](#5-download-the-right-file-for-the-right-person-as-a-file)
6. [What's still in the file: metadata and hidden text](#6-whats-still-in-the-file-metadata-and-hidden-text)
7. [Design: the quarantine room](#7-design-the-quarantine-room)
8. [Breaking the chain](#8-breaking-the-chain)
9. [Detecting it](#9-detecting-it)
10. [Check your own app](#10-check-your-own-app)
11. [Anti-patterns](#11-anti-patterns)
12. [Interview questions](#12-interview-questions)
13. [Sources](#sources)

---

## Start here — the whole chapter in plain words

Every day the post brings parcels from strangers. A sensible company doesn't open them at the reception desk, next to the safe. It has a small room at the back: thick walls, no telephone, nothing valuable. Someone opens the parcel there, takes out what's needed, puts it into a *new, own* box, and only that goes into the building.

Many applications open parcels at reception. A profile picture is uploaded, and the main server, with the database password and access to the internal network, immediately runs an image library over it. That library understands two hundred formats, some from 1990.

Checking parcels from outside ("it says picture on it") helps little. **The room helps.** That's the chapter: build the room, and never hand out the original parcel.

---

## 1. Upload: from picture to web shell

The classic, and still the most attacked: a file with *code* lands in a folder whose content the web server *executes*. **In 2026** it's mostly plugins:

- **Super Forms** for WordPress, CVE-2026-14894 (9.8): upload without login. Wordfence is quoted with over 440,000 blocked attempts.
- **Divi Form Builder**, CVE-2026-5524: the list of permitted types came **from the request itself**. The attacker sent the rule along with the file.
- **Neos**, a content system, unknown until November 2026: it processed uploads **before checking whether anyone was logged in**, its list of forbidden extensions missed `.phar`, and the web server executed such files in a public folder. *Three small mistakes, one web shell*, on the website of the hosting company Mittwald ([chapter 21 §2](21-mcp-security.md#2-case-study-mittwald-november-2026)).
- In the archive: **Starbucks** ([506646](https://hackerone.com/reports/506646), web shell) and **Semrush** ([403417](https://hackerone.com/reports/403417), code execution through a *logo* for reports).

Why checks fail:

| Check | Why it isn't enough |
|---|---|
| `Content-Type` of the request | The sender writes it |
| Extension with a list of *forbidden* ones | `.phtml`, `.php5`, `.PHP`, `x.php.`, `x.php%00.jpg` |
| First bytes ("is it a GIF?") | A file can be a valid picture *and* a script (polyglot) |
| Check in the browser | It isn't your browser |

**What does work is that nothing is ever executed:**

1. Store in **object storage**, not on the web server's disk. There, PHP is just text.
2. **You choose the name**: random ID. The original name is a text field in the database, never a path. That also ends overwriting: with chosen names, one upload replaced others' files at Mail.ru ([671605](https://hackerone.com/reports/671605)) and in GitLab ([534794](https://hackerone.com/reports/534794)).
3. Permit few types, by content *and* extension, from **your** list.
4. **Re-create instead of check.** Decode the picture and write a new one. Attached scripts don't survive that.
5. Limit size *before* reading, and number and total per user.

**Signed upload links** (browser to storage directly) are good, but fix all conditions in the signature: key, type, maximum size, minutes. If the *client* chooses the key, it chooses whose file it overwrites.

---

## 2. Parsers: GitLab, Flickr and a PDF

The file was accepted, stored correctly, and nobody executes it. *Then the thumbnail is made.*

**GitLab, CVE-2021-22205 (10.0).** Users upload pictures. To protect privacy, GitLab removes their metadata, with the well-known program ExifTool. That chose the format by *content*, not by name. A DjVu file named `.jpg` reached a function that executed part of its text. First it was thought to need a login. It didn't. At one time, half of about 60,000 reachable servers were unpatched.

> **The security feature was the entrance.** Removing metadata is right. It just happened on the main server, with a program that understands far more than pictures.

| Case | Way |
|---|---|
| **Flickr** [487008](https://hackerone.com/reports/487008), **TikTok** [1062888](https://hackerone.com/reports/1062888) | A *video* that's really a playlist. FFmpeg loads what's in it: local files, internal addresses |
| **HackerOne** [1858574](https://hackerone.com/reports/1858574) | ImageMagick, CVE-2022-44268: the finished thumbnail *contains* the content of a server file |
| **Apache Tika**, CVE-2025-66516 | XML in a form in a PDF ([chapter 23 §7](23-injection.md#7-xml-that-opens-files)) |

SVG deserves its own sentence: it's *not a picture, it's a web page* with scripts and links. Convert it to PNG, or serve it from a separate domain.

**Three rules:** permit only the formats you need *in the library too* (ImageMagick `policy.xml`, FFmpeg `-protocol_whitelist file`, with a fixed input format). Update these libraries as fast as your framework, they're just as exposed. And run them in the room from §7. The first two reduce the number of holes, the third decides what a hole is worth.

---

## 3. Archives: names that climb, files that grow

**Names that climb (Zip Slip).** A ZIP contains names, and `../../app/settings.py` is a possible name. **WinRAR, CVE-2025-8088**: archives placed files in *other* folders than the chosen one, for example into Windows' autostart. It was used in attacks before the repair (7.13) existed.

**Files that grow (bombs).** From [`limits.py`](https://github.com/Harut8/system-design/blob/main/security/labs/limits.py):

```
1 careless wrote outside: True
1 name with ..: refused: name
1 48,713 bytes -> 50,000,000: refused: too large
```

A factor of 1,000 with one ordinary file, and nested archives reach much more. Pictures do the same: a few kilobytes, 50,000 × 50,000 pixels, 10 GB of memory. (Limit *pixels*, not only bytes.)

GitLab's check for this is a lesson of its own. The component that was to **measure the unpacked size** had a flaw leading to code execution ([1609965](https://hackerone.com/reports/1609965), $33,510).

Safe unpacking, the core of it:

```python
targets = [(root / e.filename).resolve() for e in entries]
if not all(t.is_relative_to(root) and t != root for t in targets) or len(set(targets)) != len(targets):
    raise Refused("name")
for entry, target in zip(entries, targets):
    target.parent.mkdir(parents=True, exist_ok=True)
    with archive.open(entry) as source, open(target, "xb") as out:
        while chunk := source.read(64 * 1024):
            left -= len(chunk)
            if left < 0:
                raise Refused("too large")
            out.write(chunk)
```

- **All names are checked before the first byte is written.**
- **Bytes are counted as they come out.** The size stated in the archive is the sender's claim.
- `"xb"` refuses to overwrite.
- The full function unpacks into a temporary folder and renames it at the end: *all or nothing*. Our first version left half an archive behind when it stopped, and a test noticed.

Many libraries have learned (Python's `zipfile.extractall` cleans names, `tarfile` has `filter="data"`, the default since 3.14). For TAR, also mind **links**: first a link to `/etc`, then a file "in" it. DOCX, XLSX, JAR, EPUB and app packages *are* ZIP files.

---

## 4. Making PDFs: a browser inside your network

Invoices, reports, tickets: HTML is turned into PDF, usually by a headless browser. **A customer's name in that HTML is then a page opened by a browser on your internal network.** With `<iframe>` or `<script>` in it, that browser reads local files (`file://`) or internal addresses. Whatever it finds is *printed neatly in the PDF*.

- **Visma** [809819](https://hackerone.com/reports/809819): HTML in the PDF export, local files read.
- **US Department of Defense** [1628209](https://hackerone.com/reports/1628209): internal addresses reached through a PDF generator, $4,000.
- **Semrush** [2077985](https://hackerone.com/reports/2077985): the entrance was the *billing address*.

So: escape everything as HTML, switch JavaScript off if possible, forbid `file:` and all addresses except your own list, and run it in the room from §7. A library without a browser (one that draws text and tables) avoids the whole class. The same goes for link previews, screenshots and "import from URL" ([chapter 01](01-ssrf-to-cloud-account-takeover.md)).

---

## 5. Download: the right file, for the right person, as a file

**The path.** `open("/reports/" + name)` with `../../etc/passwd`, and the variants: absolute paths, encoded dots, links ([chapter 21 §8](21-mcp-security.md#8-limits-that-werent-folders-and-read-only) has the comparison in code). GitLab paid $20,000 for reading arbitrary files through *moving an issue* with an attachment ([827052](https://hackerone.com/reports/827052)). **Don't build paths from text.** Load the row by ID and tenant, and take the path from there.

**The person.** Attachments are the forgotten entrance of [chapter 24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances). The document is protected, its file sits at an address that anyone can open. First American exposed hundreds of millions that way. Rules: private bucket, access checked, then a signed link for *minutes*. Remember that whoever has the link has the file, so it doesn't belong in emails or logs.

**As a file.** An uploaded HTML or SVG file opened on *your* domain is a script on your domain, with access to the session. Four headers and one decision:

```
Content-Type: application/octet-stream
Content-Disposition: attachment; filename="report.pdf"
X-Content-Type-Options: nosniff
Content-Security-Policy: sandbox; default-src 'none'
```

The decision: serve foreign content from **a separate domain** (`example-usercontent.com`, not `files.example.com`), as Google and GitHub do. Then a script there has nothing to take. `nosniff` stops the browser from guessing that a "text file" is really HTML.

---

## 6. What's still in the file: metadata and hidden text

Files carry more than they show. Photos hold location and time. Office documents hold authors, comments and tracked changes. A PDF with black bars often still contains the *text beneath them*.

- **Remove metadata** from uploads that others see (in the room, see §2).
- **Redacting** means producing a new file without the text, not covering it. HackerOne's own report export still contained names that should have been removed ([2054222](https://hackerone.com/reports/2054222)).
- **Your own exports**: which columns, notes and internal IDs are in the XLSX, perhaps on a hidden sheet?
- **Text for machines.** White text on white, or tiny text, is invisible to people and read by the AI that summarizes the document ([chapter 10](10-ai-agents-and-developer-machines.md)).
- **Retention.** Originals, thumbnails, converted copies, temporary files, backups: when the user deletes a file, which of these remain? Tea lost ID photos that had long been unnecessary ([chapter 16](16-concurrency-configuration-and-change.md)).

---

## 7. Design: the quarantine room

```mermaid
flowchart LR
  U[User] -->|signed link, size and type fixed| Q[("Quarantine<br/>private bucket")]
  Q -->|event| W["Worker<br/>no secrets, no network,<br/>limits on memory and time"]
  W -->|newly created file| C[("Clean<br/>private bucket")]
  W -->|refused| X[Delete + report]
  C -->|check right, link for minutes| D["Separate domain<br/>example-usercontent.com"]
  D --> R[Reader]
```

The worker's features, by effect:

1. **No outgoing network.** Takes away XXE, FFmpeg playlists, SSRF from PDFs, and the return channel after code execution.
2. **No secrets.** It gets *one* file in and may write *one* out. No database, no cloud role with more than that.
3. **One file, one process**, then it's thrown away. The next customer's file isn't in the same memory.
4. **Limits** on time, memory, processes and disk. A bomb ends one container.
5. **Not root, read-only file system**, seccomp, and for high risk a small virtual machine (gVisor, Firecracker).

**Virus scanners** find *known* malware for your *readers*. They don't protect your parser, and they are parsers themselves. If you use one: the file stays in quarantine until the result, and *exactly the scanned bytes* are released (compare the hash). If the client can replace the file between scan and release, you've scanned something else.

**For small teams:** a separate cloud function without rights, without network access, with a maximum time gives most of it, in a day.

---

## 8. Breaking the chain

| Control | Would have cut |
|---|---|
| Storage where nothing is executed, own names | Super Forms, Neos, Starbucks |
| Type list on the server, login before processing | Divi, Neos |
| Conversion without network or secrets | GitLab, Flickr, TikTok, Tika, Visma |
| Few formats enabled in the libraries | GitLab, ImageMagick |
| Checked names, counted bytes | WinRAR, bombs |
| Separate domain, `attachment`, `nosniff` | Scripts in uploads |
| Right checked per download, short links | First American |

---

## 9. Detecting it

| Signal | Points to |
|---|---|
| The conversion process starts a shell or a network connection | Successful attack. There's no harmless explanation |
| Conversions that end in timeouts or lack of memory | Bombs, or trying |
| Content doesn't match the extension | Trying |
| A new file with a script extension in a web folder | Web shell |
| Requests to `.php` or `.jsp` below `/uploads/` | Someone looks for theirs |
| One user loads many attachments with ascending IDs | §5 |

---

## 10. Check your own app

**Which old parsers are in your image?** Each needs a reason:

```bash
for p in convert magick exiftool ffmpeg gs soffice wkhtmltopdf pdftotext unrar 7z; do command -v "$p"; done
```

**Unpacking and paths built from names:**

```bash
grep -rnE 'extractall\(|unpack_archive|\.extract\(|path\.join\([^)]*(filename|req\.|params|name)|send_file\(|sendFile\(' --include='*.py' --include='*.ts' --include='*.js' --exclude-dir=node_modules .
```

**How are uploads delivered?** Look for the separate domain, `attachment` and `nosniff`:

```bash
curl -sI https://staging.example.com/files/TEST-ID | grep -iE '^(HTTP|content-type|content-disposition|x-content-type|content-security)'
```

Upload on **staging**, and watch what happens:

- [ ] An HTML file named `.jpg`, and an SVG with a script. Is it executed when opened?
- [ ] A text file named `../../x.txt`, and one with the name of an existing file
- [ ] A small picture with enormous dimensions
- [ ] An archive with `../`, a link, and 1 GB of zeros
- [ ] `<img src="https://your-test-address/">` as the name on an invoice: does the PDF generator call?
- [ ] A photo with location data: is it still there after download?
- [ ] An attachment's address in a private window, without login. And tomorrow?
- [ ] Delete the file. Then try the thumbnail and the old link

**Fix in this order:** upload folders where code runs → conversion away from the main server and off the network → attachments without a check → separate domain → archives → metadata.

---

## 11. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Trusting `Content-Type` | Attacker writes it | Your own list, re-create |
| List of forbidden extensions | One is missing | List of permitted ones |
| Original name as path | `../`, overwriting | Random ID |
| Thumbnail in the web server | GitLab | Separate worker |
| "ImageMagick handles everything" | That's the problem | Three formats |
| Public bucket with random names | Links travel | Private, signed, short |
| Uploads on the main domain | Script with the session | Separate domain |
| Virus scanner as *the* protection | Unknown files, and it's a parser | Plus isolation |
| Trusting the size stated in the archive | A claim | Count |
| Black bars over text | The text is below | New file |

---

## 12. Interview questions

**Q1. Design profile picture upload.**
Signed link to a private quarantine bucket, 10 MB, two types. An isolated function without network decodes, limits pixels, writes a new WebP in fixed sizes without metadata, under a random name. Delivery from a separate domain with a long cache. The old picture is deleted, including copies.

**Q2. Why isn't checking the first bytes sufficient?**
It shows a file *begins* like a PNG. It can also be a script, and a valid PNG can still trigger a flaw in the decoder. Re-creating solves the first, isolation the second.

**Q3. Users import ZIP files. What do you check?**
Names after resolving, all before writing; links; number; bytes while unpacking; duplicate names; nested archives not automatically. Into a new folder, all or nothing, in an isolated process.

**Q4. Your PDF service was reported for SSRF. What do you do today, and what this month?**
Today: cut its network except for your own addresses, escape inputs, and check whether it has cloud rights and what it called. This month: own environment without secrets, or a library without a browser.

**Q5. Where does a virus scanner belong?**
Between quarantine and release, for the protection of the *recipients*. With a hash comparison, in isolation itself, and with a decision about what happens if it fails: hold back.

---

## Sources

**What this rests on:** advisories and press read as search summaries. The Neos case is from Mittwald's own report. HackerOne reports are quoted by title from a public archive. Numbers from the lab are our own.

- Super Forms: [summary](https://mallory.ai/vulnerabilities/CVE-2026-14894), [on the number of attempts](https://securityarsenal.com/blog/cve-2026-14894-super-forms-arbitrary-file-upload-under-active-exploitation-440000-attack-attempts-target-wordpress-sites) (secondary; we didn't find the original)
- Neos: [Mittwald's post-mortem (German)](https://www.mittwald.de/blog/mittwald/postmortem-wie-ein-angreifer-ueber-unseren-mcp-server-und-neos-eindrang)
- GitLab: [Rapid7](https://www.rapid7.com/blog/post/ra-cve-2021-22205-analysis/), [CERT-EU](https://www.cert.europa.eu/publications/security-advisories/2021-060/), [NVD](https://nvd.nist.gov/vuln/detail/CVE-2021-22205)
- WinRAR: [NVD](https://nvd.nist.gov/vuln/detail/CVE-2025-8088), [Qualys](https://threatprotect.qualys.com/2025/08/11/winrar-path-traversal-vulnerability-exploited-in-the-wild-cve-2025-8088/)
- Apache Tika: [NVD](https://nvd.nist.gov/vuln/detail/CVE-2025-66516)
- OWASP, *File Upload Cheat Sheet*: https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
- Python, *tarfile extraction filters*: https://docs.python.org/3/library/tarfile.html#extraction-filters
- Report titles: https://github.com/reddelexc/hackerone-reports
