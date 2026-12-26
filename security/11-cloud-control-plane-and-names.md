# 11 — The cloud control plane, and the danger of names

> **Prerequisites:** [`01-ssrf-to-cloud-account-takeover.md`](01-ssrf-to-cloud-account-takeover.md) (instance roles),
> [`06-ci-cd-and-package-supply-chain.md`](06-ci-cd-and-package-supply-chain.md) (OIDC from CI).
> **Feeds into:** [`12-breaking-the-chain.md`](12-breaking-the-chain.md).
>
> **THESIS:** in the cloud the API *is* the infrastructure, so whoever holds a session can change what your system is. Two weaknesses recur: a **human or
> pipeline identity that can do more than its job**, and a **reference by name** (a bucket, an image, a repository) that someone else can claim. And the
> Bybit theft shows a third: approval is worthless if the attacker controls what the approver *sees*.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Case study: Bybit, February 2025](#1-case-study-bybit-february-2025)
2. [What the case teaches people without a crypto wallet](#2-what-the-case-teaches-people-without-a-crypto-wallet)
3. [Names that someone else can own](#3-names-that-someone-else-can-own)
4. [Trust policies that trust too many](#4-trust-policies-that-trust-too-many)
5. [Permissions that add up to admin](#5-permissions-that-add-up-to-admin)
6. [When the attacker wants to destroy](#6-when-the-attacker-wants-to-destroy)
7. [Breaking the chain](#7-breaking-the-chain)
8. [Check your own account](#8-check-your-own-account)
9. [Detecting it](#9-detecting-it)
10. [Anti-patterns](#10-anti-patterns)
11. [Interview questions](#11-interview-questions)
12. [Sources](#sources)

---

## Start here — the whole chapter in plain words

Two stories.

A company needs three directors to sign each large payment. A thief doesn't forge a signature. The thief replaces the *printer*, so the page the directors see says "pay the usual supplier", and the page they sign says something else. All three signatures are genuine.

A company sends its post to "Mr Smith, Main Street". Mr Smith moves away. Someone else moves in and puts the name Smith on the door. The post keeps arriving.

The first is Bybit. The second is what happens to deleted buckets, renamed repositories and public images.

---

## 1. Case study: Bybit, February 2025

> **21 February 2025.** About $1.5 billion in Ethereum was stolen from the exchange Bybit, the largest known crypto theft at the time (for the 2026 cases, see [chapter 13](13-money-banks-payments-and-crypto.md) §6). The FBI attributed it to North Korea. The smart contracts had no bug. Bybit's own systems weren't the entry point.

Bybit used a multi-signature wallet from Safe{Wallet}: several people had to approve each transfer in Safe's web interface.

| Link | Detail |
|---|---|
| 1 | 4 February: a **Safe developer's** laptop was compromised after running a malicious Docker project |
| 2 | The attacker used the developer's **AWS session tokens**. MFA had been passed already. An attempt to register an MFA device of their own failed |
| 3 | For two weeks they worked within the 12-hour session lifetime, following the developer's hours |
| 4 | 19 February: a **JavaScript file in the S3 bucket** serving the web interface was replaced. It activated only for Bybit's wallet |
| 5 | 21 February: the signers saw a normal transfer. Their devices were asked to sign a different one, which handed over control of the wallet contract |
| 6 | Minutes after the theft, the original JavaScript was restored |

Link by link, what would have broken it:

| Link | Control |
|---|---|
| 1 | Unknown projects run in a disposable machine without cloud access (chapter 10 §8) |
| 2, 3 | Sessions tied to the company network or device; short lifetimes; no standing production write for people |
| 4 | **Only the pipeline can write to the production bucket.** An alert on any other writer |
| 4 | Integrity: the browser or a monitor compares hashes with the published build |
| 5 | Verification **on another channel**: the hardware device shows the true contents, or a second system decodes the transaction |

Link 5 is the last line and the most neglected. The hardware wallets displayed data that people couldn't read, so they approved what the screen said. That's *blind signing*.

---

## 2. What the case teaches people without a crypto wallet

Replace the words. Your company has a bucket with JavaScript, a developer with access to it, and people who approve important actions in a web page.

**Your static assets are production code.** If ten engineers can `s3 cp` to the frontend bucket, ten laptops can change what every customer runs. Most teams protect the backend deployment more than this bucket.

**Approvals need an independent view.** Wherever two people must approve (payments, deployments, access requests), ask: *do both see the action through the same system?* If so, compromising that system defeats both. Send the approver the essentials (amount, recipient, commit hash) through a second path, generated from the **stored** request, not from the screen.

**Targeted malice passes tests.** The code acted for one customer only, so no canary deployment or error rate would have shown it. File integrity would have.

---

## 3. Names that someone else can own

A reference by name is a promise about the future: the name will still belong to the same party.

| Case | The name | What went wrong |
|---|---|---|
| **whoAMI** (Datadog, February 2025) | AWS machine image name | Code searched for the latest image matching a pattern **without naming the owner**. Anyone can publish a public image with that name. Datadog estimated about 1% of the organizations it monitors were affected, and AWS's internal test systems were too |
| **CDK bootstrap bucket** (Aqua, October 2024) | `cdk-hnb659fds-assets-<account>-<region>` | A predictable name. If the bucket had been deleted, an attacker could create it and have the deployment read *their* templates |
| **Abandoned buckets** (watchTowr, February 2025) | About 150 deleted S3 buckets | Researchers registered them again and received some **eight million requests** in two months, for software updates and configuration among others |
| **Dangling DNS** | `promo.example.com` | Chapter 02 §3 |
| **Renamed GitHub organization** | `repo:old-name/app:*` in a trust policy | Someone takes the old name and matches your policy (§4) |
| **polyfill.io** | A domain that was sold | Chapter 02 |
| **Package names** | Internal names on a public registry | Chapter 06 |

One rule covers all seven: **pin the owner or the content, not only the name.**

```hcl
data "aws_ami" "base" {
  most_recent = true
  owners      = ["099720109477"]   # Canonical. Without this line, anyone.
  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }
}
```

- S3 calls: pass `ExpectedBucketOwner`, or an `aws:ResourceAccount` condition in the policy.
- Images: by digest. Actions: by commit hash. AMIs: turn on **Allowed AMIs** for the whole account.
- **Deleting something other systems still refer to is the dangerous moment.** Remove the references first. If the bucket name is public knowledge, keep it, empty and blocked.

---

## 4. Trust policies that trust too many

GitHub Actions can assume a cloud role through OIDC with no stored key. It's the right design (chapter 06), if the trust policy says *which* repository:

```json
"Condition": {
  "StringEquals": {
    "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
    "token.actions.githubusercontent.com:sub": "repo:acme/shop:environment:production"
  }
}
```

Without the `sub` line, **any** GitHub repository in the world can assume the role. Datadog's researchers found more than 500 such roles across over 275 AWS accounts. AWS now [rejects new trust policies](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_providers_oidc_secure-by-default.html) without that condition, but old ones remain, and a loose wildcard has nearly the same effect:

| `sub` pattern | Who can assume it |
|---|---|
| *(missing)* | Anyone on GitHub |
| `repo:acme*` | Also an organization called `acme-evil` |
| `repo:acme/*` | Every repository in the organization, including the old hackathon one |
| `repo:acme/shop:*` | Any branch, and pull-request workflows of that repository |
| `repo:acme/shop:environment:production` | Only jobs that pass the environment's protection rules |

The same check applies to vendors that ask for a cross-account role. Require an **`ExternalId`** that the vendor generates for you. Otherwise another of the vendor's customers could enter your role's ARN and have the vendor read your account: the confused deputy.

---

## 5. Permissions that add up to admin

Privilege escalation in IAM seldom uses a bug. Combinations do it:

| Permission | Becomes |
|---|---|
| `iam:PassRole` + `lambda:CreateFunction` + invoke | Code running as **any role that can be passed** |
| `iam:PassRole` + `ec2:RunInstances` | The same, with an instance |
| `iam:CreatePolicyVersion` or `AttachUserPolicy` | Write your own permissions |
| `iam:UpdateAssumeRolePolicy` | Make yourself trusted by an admin role |
| `lambda:UpdateFunctionCode` | Whatever role the function has |
| `ssm:SendCommand` | A shell on every managed instance, with its role |
| Write access to the **Terraform state** bucket, or to run plans | Whatever the pipeline can do. State also contains secrets in plain text |

`PassRole` with `Resource: "*"` is the first thing to look for. Limit it to named roles, and add the `iam:PassedToService` condition.

The deployment pipeline is often the most powerful identity in the company. Give it a **permissions boundary**, separate plan (read-only, for pull requests) from apply (protected branch and approval), and keep each environment in its own account.

---

## 6. When the attacker wants to destroy

> **Case: Codefinger, January 2025.** Attackers with stolen AWS keys used S3's own feature for customer-provided encryption keys (SSE-C) to **re-encrypt objects with a key AWS never stores**, and set a lifecycle rule to delete them within a week.

No malware and no vulnerability, only valid API calls. AWS can't recover the data. S3 began disabling SSE-C by default for new buckets in April 2026. Older buckets keep the setting you gave them, so check.

Another precedent is Code Spaces, a hosting company that closed in 2014. An attacker in its AWS console deleted its data **and its backups**, which were in the same account.

**A backup the production account can delete isn't a backup.** Copy it to a separate account with different administrators, turn on Object Lock or a vault lock, and restore it on a schedule.

---

## 7. Breaking the chain

**1. People have no standing write access to production.** They read. Changes go through the pipeline, or through temporary, approved, logged elevation.

**2. Organization-level denies**, which hold even when an account admin is compromised:

```json
{
  "Effect": "Deny",
  "Action": ["cloudtrail:StopLogging", "cloudtrail:DeleteTrail",
             "guardduty:DeleteDetector", "organizations:LeaveOrganization"],
  "Resource": "*"
}
```

Add: only approved regions, no new IAM users with access keys, and no SSE-C if you don't use it.

**3. A data perimeter.** Policies that say "only our identities, only our resources, only from our networks", using `aws:PrincipalOrgID`, `aws:ResourceOrgID` and `aws:SourceVpc`. A stolen session used from elsewhere then fails. It's a substantial project, so begin with the most valuable buckets.

**4. Pin owners** (§3) and **exact subjects** (§4).

**5. An account per environment and per trust level.** It's the one strong boundary the cloud provides.

| Control | Bybit | whoAMI | OIDC wildcard | Codefinger |
|---|---|---|---|---|
| No standing write for people | ✔ | – | – | limits |
| Data perimeter by network | ✔ | – | – (GitHub's network is outside) | ✔ |
| Pin owner or subject | – | ✔ | ✔ | – |
| Backups in another account | – | – | – | ✔ (recovery) |
| Independent view for approvers | ✔ | – | – | – |

---

## 8. Check your own account

```bash
# Machine images looked up without an owner. Inspect each data block.
grep -rn -A8 'data "aws_ami"' --include='*.tf' . | grep -E 'data "aws_ami"|owners'
```

```bash
# Every role GitHub can assume, with its conditions
aws iam list-roles --query "Roles[].{n:RoleName,p:AssumeRolePolicyDocument}" --output json \
 | jq -r '.[] | select(.p|tostring|contains("token.actions.githubusercontent.com"))
          | .n as $n | [.p.Statement] | flatten[] | "\($n)  \(.Condition // "NO CONDITION")"'
```

```bash
# Who has written to the frontend bucket? Requires S3 data events in CloudTrail Lake or Athena.
# SELECT userIdentity.arn, count(*) FROM trail WHERE eventName='PutObject'
#   AND requestParameters.bucketName='my-frontend' GROUP BY 1
```

- [ ] List access keys older than 90 days. Each belongs in a plan for removal.
- [ ] Which people can write to the bucket or CDN that serves your JavaScript?
- [ ] Search code and documentation for bucket names. Does each still exist, and is it yours?
- [ ] From the production admin role, try to delete last night's backup, on a test object. It should fail.
- [ ] Choose your most dangerous approval. Do the approvers see it through a system the requester controls?

---

## 9. Detecting it

- **Writes to the frontend bucket by anything but the pipeline role.** One rule, almost no noise, and it targets the decisive step of the Bybit chain.
- **MFA device registration**, successful or failed. Bybit's intruder tried it and failed, days before the theft.
- **The same session used from two networks.**
- **`GetCallerIdentity` from a new address**, often an attacker's first call.
- **`PutObject` or `CopyObject` with customer-provided keys**, if you never use them; new lifecycle rules with short expiry.
- **Changes to trust policies.**

S3 data events aren't logged by default and cost money. Turn them on for the few buckets that hold code, backups or personal data.

---

## 10. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| Developers with write access to the static-assets bucket | One laptop changes the product for all users | Pipeline only |
| `most_recent = true` without `owners` | Attacker's image boots in your account | Pin the owner |
| Wildcards in `sub` | Unrelated repositories deploy | Exact repository and environment |
| `PassRole` on `*` | Every role is reachable | Named roles |
| Backups in the same account | Deleted along with the data | Separate account, locked |
| Two approvers, one screen | One compromise beats both | Independent rendering |

---

## 11. Interview questions

**Q1. Bybit had multi-signature approval. Why didn't it help?**
All signers used the same compromised interface, and their devices didn't show readable content. Multi-party approval protects against a dishonest signer, not against a dishonest display.

**Q2. How can deleting a bucket be a vulnerability?**
Bucket names are reused. If software, documentation or templates still refer to it, the next owner controls what they receive.

**Q3. A developer's AWS session is stolen. Which control limits it most?**
That the person had only read access to production. Next come conditions on network or device, and a short session. MFA doesn't help, since the session has already passed it.

**Q4. Review: `sub` is `repo:acme/*`. What do you say?**
Every repository in the organization, on any branch, can assume this role, so its security equals that of the least protected repository. Restrict it to one repository and a protected environment.

---

## Sources

- Elastic Security Labs, *Bit ByBit*: https://www.elastic.co/security-labs/bit-bybit
- FBI, *North Korea Responsible for $1.5 Billion Bybit Hack*: https://www.ic3.gov/PSA/2025/PSA250226
- Datadog Security Labs, *whoAMI: A cloud image name confusion attack*: https://securitylabs.datadoghq.com/articles/whoami-a-cloud-image-name-confusion-attack/
- Aqua Security, *AWS CDK Risk*: https://www.aquasec.com/blog/aws-cdk-risk-exploiting-a-missing-s3-bucket-allowed-account-takeover/
- watchTowr, *8 Million Requests Later*: https://labs.watchtowr.com/8-million-requests-later-we-made-the-solarwinds-supply-chain-attack-look-amateur/
- Datadog Security Labs, *Exploiting vulnerabilities in GitHub-to-AWS keyless authentication*: https://securitylabs.datadoghq.com/articles/exploring-github-to-aws-keyless-authentication-flaws/
- AWS, *The confused deputy problem*: https://docs.aws.amazon.com/IAM/latest/UserGuide/confused-deputy.html
- Halcyon, *Codefinger*: https://www.halcyon.ai/blog/abusing-aws-native-services-ransomware-encrypting-s3-buckets-with-sse-c
- AWS, *Data perimeters on AWS*: https://aws.amazon.com/identity/data-perimeters-on-aws/
