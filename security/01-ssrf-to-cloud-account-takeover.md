# 01 — From a URL field to the cloud account

> **Prerequisites:** [`00-thinking-in-attack-chains.md`](00-thinking-in-attack-chains.md),
> [`identity/12`](../identity/12-workload-and-service-identity.md) (why workloads have identities at all).
> **Feeds into:** [`07-container-to-cluster-to-cloud.md`](07-container-to-cluster-to-cloud.md) (the same credentials,
> reached from a pod), [webhook delivery design](../solutions/webhook-delivery-design.md) (a product built on this risk).
>
> **THESIS:** server-side request forgery is dangerous because it **lends an attacker your server's network position**, and
> cloud platforms hand out credentials based on network position. Validating URLs in application code helps, but it is the
> weakest layer. The chain is broken by three independent controls: egress that can't reach internal
> addresses, metadata that won't answer a simple request, and roles that aren't worth stealing.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Where SSRF hides](#1-where-ssrf-hides)
2. [Link two: the metadata service](#2-link-two-the-metadata-service)
3. [Link three: what the role can do](#3-link-three-what-the-role-can-do)
4. [Case study: Capital One, 2019](#4-case-study-capital-one-2019)
5. [Why URL validation keeps failing](#5-why-url-validation-keeps-failing)
6. [Code: a fetcher that checks what it connects to](#6-code-a-fetcher-that-checks-what-it-connects-to)
7. [Breaking the chain, layer by layer](#7-breaking-the-chain-layer-by-layer)
8. [Detecting it](#8-detecting-it)
9. [Check your own app](#9-check-your-own-app)
10. [Anti-patterns](#10-anti-patterns)
11. [Interview questions](#11-interview-questions)
12. [Sources](#sources)

---

## Start here — the whole chapter in plain words

Your app has a field where users type a URL, and your server fetches it. A user types an address that only your server can
reach. Your server fetches it and shows them the answer. That is **SSRF**: they're using your server as a messenger into
places they can't go.

In the cloud, one of those places is special. Every virtual machine can ask a local address, `169.254.169.254`, "who am I and what
are my credentials?" It exists so that programs don't need passwords in config files. If the messenger can be sent there, the
attacker gets the machine's credentials, and from then on they talk to the cloud provider directly, from their own laptop.

What happens next depends entirely on what that machine was allowed to do.

---

## 1. Where SSRF hides

> **In plain words.** Anywhere the server makes a request and a user influences where it goes.

The obvious cases are link previews, webhooks and "import from URL". The ones teams miss:

| Feature | Why it fetches |
|---|---|
| HTML-to-PDF and screenshot services | A headless browser loads every image, iframe and stylesheet in the user's HTML |
| Image, SVG and video processing | Some formats reference external files |
| XML parsing with external entities enabled (XXE) | The parser itself resolves URLs |
| OAuth/OIDC discovery, JWKS, SAML metadata | Endpoints come from a document the other side controls ([identity/06](../identity/06-well-known-discovery-and-metadata.md)) |
| Reverse proxies and gateways | A misconfigured upstream makes the *proxy* the messenger |
| "Test connection" buttons for databases, SMTP, LDAP | They connect to any host and port, with helpful errors |
| AI agents with a fetch or browse tool | The model picks the URL, and page content can steer the model ([ai-rag/28](../ai-rag/28-agentic-security-owasp-and-mcp-threats.md)) |

**Full-read versus blind.** If the response comes back to the user, SSRF reads data. If it doesn't, it's *blind*, and it still
maps the network (a refused port answers faster than a filtered one) and still triggers side effects on internal
endpoints that act on a GET. "We don't return the body" lowers the impact without removing the capability.

---

## 2. Link two: the metadata service

`169.254.169.254` is a link-local address the hypervisor answers. On AWS it serves the instance role's temporary
access key, secret and session token. The caller proves nothing except that it's on the machine.

**IMDSv1** answers a plain GET. That is exactly what a basic SSRF can produce.

**IMDSv2** requires a session: first a `PUT` to get a token, then the token in a custom header on each request. That defeats
most SSRF for specific reasons worth knowing:

| Property | What it stops |
|---|---|
| Token needs a `PUT` | SSRF that can only issue GETs |
| Token goes in a custom header | SSRF that controls the URL but not the headers |
| `PUT` carrying `X-Forwarded-For` is refused | Misconfigured reverse proxies, which usually add it |
| The PUT response's IP hop limit (TTL) defaults to 1 on plain EC2 | The token crossing one more network hop, such as a container bridge |

**It is not a complete fix.** An SSRF that controls method *and* headers gets through, and code execution on the machine simply
asks properly. The hop limit also depends on how the instance was made: Amazon Linux 2023 AMIs and EKS managed node
groups default to **2** so that containers work, which means pods can reach the node's role unless you change it
([chapter 07](07-container-to-cluster-to-cloud.md) §4).

Other platforms: Google Cloud requires a `Metadata-Flavor: Google` header, and Azure requires `Metadata: true`, both
for the same reason. Container platforms have their own local credential endpoints (Amazon ECS uses `169.254.170.2`), so a
blocklist with a single address in it is incomplete.

---

## 3. Link three: what the role can do

With the credentials in hand, the attacker no longer needs your bug. They call the cloud API from elsewhere until the
credentials expire, and can fetch fresh ones while the SSRF stays open. The questions they ask are the ones you should ask first:

1. **What can I read?** `s3:GetObject` on `*`, secrets managers, snapshots, container registries.
2. **What can I become?** Some permissions are equivalent to administrator because they let you act as someone else.
3. **What persists?** New access keys, new trust policies, changed function code.

The second group deserves a list, because these look harmless in a policy review:

| Permission | Why it is really "become another role" |
|---|---|
| `iam:PassRole` with `lambda:CreateFunction` + invoke, or `ec2:RunInstances` | Start compute that runs *as* a stronger role, then use it |
| `iam:CreatePolicyVersion`, `iam:AttachRolePolicy`, `iam:PutRolePolicy` | Rewrite your own permissions |
| `iam:UpdateAssumeRolePolicy` | Let yourself assume any role you can edit |
| `iam:CreateAccessKey` on other users | Log in as them |
| `lambda:UpdateFunctionCode` | Run your code as that function's role |
| `ssm:SendCommand`, `ssm:StartSession` | Shell on instances with other roles |
| `sts:AssumeRole` on `*` | Everything whose trust policy allows this account |

A chain with one of these in it doesn't end at the first role.

---

## 4. Case study: Capital One, 2019

> **What happened.** An outsider obtained data on about 100 million people in the United States and 6 million in Canada.
> The US Department of Justice described the entry point as a misconfigured web application firewall. The company was fined
> $80 million and settled customer lawsuits for $190 million.

The chain, as reconstructed from the court filings, the company's statement and Krebs on Security's reporting:

| Link | What failed | Capability gained |
|---|---|---|
| 1 | A misconfigured WAF (reported to be open-source ModSecurity) could be made to relay requests | HTTP from inside the environment |
| 2 | The relayed request reached the metadata service and returned credentials for the WAF's role | The WAF's identity |
| 3 | That role could list buckets and read the files in them | Bulk read of customer data |
| 4 | Nothing stopped or flagged a firewall reading storage in bulk | Time |

Three things to take from it:

**The component that failed was a security product.** A WAF is a reverse proxy: it sits at the edge, parses hostile input, and
makes requests on behalf of strangers. It deserves *less* privilege than what it protects.

**Encryption at rest didn't help.** Data encrypted transparently by the storage service is decrypted for any identity allowed to
read it. That protects against stolen disks, not stolen roles.

**An outsider found it.** The company learned from an email to its responsible-disclosure address on 17 July 2019 and
confirmed the incident two days later. A published way to report problems is a real detection control (chapter 12 §7).

AWS released IMDSv2 in November 2019, describing it as defense in depth against open firewalls, reverse proxies and SSRF.

---

## 5. Why URL validation keeps failing

The instinctive fix is `if "169.254" in url: reject`. It fails because a URL is a *program* that several components interpret, and
the check and the connection interpret it differently.

| Gap | What goes wrong |
|---|---|
| **Many spellings** | IPv4 addresses have decimal, octal and hex forms; IPv6 can embed IPv4 (`::ffff:a.b.c.d`, NAT64, 6to4) |
| **Names aren't addresses** | Any public domain can have an A record pointing at a private address |
| **Time of check, time of use** | Validate a hostname, then let the HTTP library resolve it again: the second answer can differ. This is **DNS rebinding** |
| **Redirects** | The first URL is fine and the 302 isn't |
| **Parser disagreement** | Your validator and your HTTP client may extract different hosts from one odd string |
| **Allowlisted hosts that redirect** | An open redirect on a trusted domain defeats the allowlist |

All but the last share a cause: **the thing checked is not the thing connected to.** So check the resolved address, and then
connect to that exact address.

---

## 6. Code: a fetcher that checks what it connects to

The full version is in [`labs/safe_fetch.py`](https://github.com/Harut8/system-design/blob/main/security/labs/safe_fetch.py),
with tests. The important parts:

```python
NAT64 = ipaddress.ip_network("64:ff9b::/96")

def is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if ip.version == 6:
        # These IPv6 forms carry an IPv4 destination; judge that one.
        embedded = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if embedded is None and ip in NAT64:
            embedded = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if embedded is not None:
            ip = embedded
    return ip.is_global and not ip.is_multicast

def resolve_public(host: str, port: int) -> str:
    ...
    # One private answer among public ones is an attack or a misconfiguration: refuse all.
    if not addresses or not all(is_public(a) for a in addresses):
        raise Blocked("destination not allowed")
    return addresses[0]
```

Then the step most implementations skip, connecting to the checked address while still verifying TLS for the hostname:

```python
class PinnedHTTPSConnection(http.client.HTTPSConnection):
    def connect(self) -> None:
        raw = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._ctx.wrap_socket(raw, server_hostname=self.host)
```

Design choices:

- **Allow "global", don't block "private".** `is_global` excludes loopback, RFC 1918, link-local, carrier-grade NAT and
  reserved ranges in one test. A handwritten blocklist always misses one.
- **No redirects.** If the product needs them, treat each hop as a new URL and run every check again, with a hop limit.
- **HTTPS on 443 only.** Plain HTTP and arbitrary ports turn a preview feature into a port scanner.
- **One error message.** "Connection refused" and "timed out" are answers to someone mapping your network. Log the
  detail, return "couldn't fetch that URL".

**What it doesn't do.** The overall deadline covers the body only: a server that drips its *headers* can hold a connection for
longer, so run fetches in a worker with a hard kill. A headless browser won't use this function at all, because it
does its own networking. Both are reasons to have §7's first layer.

---

## 7. Breaking the chain, layer by layer

In the order that gives the most protection per hour spent:

**1. Network: the fetcher can't reach anything internal.** Run URL-fetching workloads in their own subnet or namespace, whose
only way out is an egress proxy that refuses private and link-local destinations. This holds when the code
is wrong, when a browser does the fetching, and when someone adds a second fetch path next year. Security groups and
network ACLs don't filter traffic to the EC2 metadata address, so handle that one with layer 2 as well.

**2. Metadata: require IMDSv2, hop limit 1.** Set it account-wide so that new instances inherit it:

```bash
aws ec2 modify-instance-metadata-defaults --region eu-west-1 \
  --http-tokens required --http-put-response-hop-limit 1
```

That sets defaults for *new* instances only; existing ones need `modify-instance-metadata-options`. Look at the
`MetadataNoToken` CloudWatch metric first to find software still using v1. If the workload needs no AWS access, give it no role.

**3. Identity: a role that's boring to steal.** Name the bucket and the prefix. Split the export job from the web
tier, so the web tier doesn't carry the export job's access. Add an organization-level guardrail (a service control policy) that
denies IAM changes to workload roles. For sensitive buckets, a policy condition such as `aws:SourceVpce` makes credentials useless
from outside your network. Test it carefully, because AWS services acting on your behalf may not use that path.

**4. Application: the safe fetcher from §6**, and an allowlist instead whenever the set of destinations is known.

| Layer | Stops link | Fails when |
|---|---|---|
| Egress proxy | 1 | A workload bypasses it |
| IMDSv2, hop 1 | 2 | Attacker controls method and headers, or has code execution |
| Scoped role | 3 | The role legitimately needs the data |
| Safe fetcher | 1 | Another code path fetches without it |

No row covers every case, and no two rows fail for the same reason. That is what independent layers look like.

---

## 8. Detecting it

- **Instance credentials used from outside.** A role issued to an EC2 instance should call AWS from your addresses. GuardDuty has
  finding types for exactly this (`UnauthorizedAccess:IAMUser/InstanceCredentialExfiltration`).
- **A role doing something new.** A web role that calls `ListBuckets` for the first time ever is worth waking someone. This
  signal is cheap because machine identities are repetitive.
- **Denied egress.** The proxy's deny log for `169.254.0.0/16` and private ranges should be empty. Alert on any entry.
- **Canary credentials.** A decoy key whose only purpose is to be stolen (chapter 12 §5).

S3 object reads aren't in CloudTrail by default: turn on data events for sensitive buckets, or you'll know the role was stolen
and not what was read.

---

## 9. Check your own app

**Where it appears.** Webhooks you call, "import from URL", link previews, avatar by URL, PDF and screenshot generation, SSO metadata URLs, AI agents that browse. Find the calls:

```bash
grep -rnE "requests\.(get|post)|httpx\.|urlopen|axios|fetch\(|HttpClient|puppeteer|wkhtmltopdf" --include='*.py' --include='*.ts' --include='*.js' --include='*.java' src/
```

For each hit, ask whether any part of the URL comes from a user, a tenant's settings or a stored record.

**Test it, in staging.** Point each feature at a server you control and look at who connects. Then try each of these; all must be refused:

- [ ] `http://169.254.169.254/` and `http://127.0.0.1:<a port you run>/`
- [ ] A hostname of yours whose DNS record is `127.0.0.1`
- [ ] A URL of yours that **redirects** to `http://127.0.0.1/`
- [ ] `http://[::ffff:127.0.0.1]/`

**Check the second link.** On AWS, this lists instances that still accept the old metadata protocol:

```bash
aws ec2 describe-instances --query \
 "Reservations[].Instances[?MetadataOptions.HttpTokens!='required'].[InstanceId,MetadataOptions.HttpPutResponseHopLimit]" --output text
```

**Fix in this order:** require IMDSv2 (an hour), route the feature through a checked fetcher (a day), reduce the role (a week), egress proxy (a project).

---

## 10. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| Substring or regex checks on the URL | Bypassed by spelling, DNS and redirects | Check the resolved address, connect to that address |
| Validate, then call `requests.get(url)` | Second DNS lookup, redirects followed | Pin the address, disable redirects |
| Blocking only `169.254.169.254` | Misses IPv6, container endpoints, internal services | Allow only global addresses, plus egress policy |
| IMDSv2 "optional" | v1 still answers; nothing gained | `HttpTokens=required` |
| One role shared by all services | Any service's bug has every service's reach | One role per workload |
| Returning raw fetch errors to users | Internal port scanner with a UI | Generic error, detailed log |
| Broad permissions on WAFs, proxies, scanners | The most exposed component is the most powerful | Edge components get the least |

---

## 11. Interview questions

**Q1. Design a safe webhook sender.**
Dedicated workers in an isolated network with no cloud role, sending through an egress proxy that denies non-global
addresses. Resolve once, check, connect to the pinned address, no redirects, tight timeouts and size caps. Sign payloads,
and show customers a coarse status, not raw errors. See the [full design](../solutions/webhook-delivery-design.md).

**Q2. Does IMDSv2 fix SSRF?**
No. It breaks one link, SSRF-to-credentials, for requests that can't set a method and headers. The SSRF can still reach
other internal services, and code execution still gets credentials.

**Q3. What is DNS rebinding and what stops it?**
A hostname resolves to a safe address during the check and an internal one during the connection. Resolving once and
connecting to that address stops it; caching the verdict for the *hostname* doesn't.

**Q4. The bucket was encrypted with KMS. Why was the data readable?**
The role was allowed to use the key, so decryption was transparent. Encryption adds a boundary only when the key's
permissions are narrower than the data's.

---

## Sources

- US Department of Justice, case page and releases: https://www.justice.gov/usao-wdwa/united-states-v-paige-thompson
- Capital One, incident announcement: https://investor.capitalone.com/news-releases/news-release-details/capital-one-announces-data-security-incident
- Krebs on Security, *What We Can Learn from the Capital One Hack*: https://krebsonsecurity.com/2019/08/what-we-can-learn-from-the-capital-one-hack/
- AWS, *Defense in depth against open firewalls, reverse proxies, and SSRF* (IMDSv2): https://aws.amazon.com/blogs/security/defense-in-depth-open-firewalls-reverse-proxies-ssrf-vulnerabilities-ec2-instance-metadata-service/
- AWS, configuring instance metadata options: https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-options.html
- AWS, IMDSv2 on Amazon Linux 2023: https://docs.aws.amazon.com/linux/al2023/ug/imdsv2.html
- OWASP SSRF Prevention Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html
- Python `ipaddress` documentation: https://docs.python.org/3/library/ipaddress.html
