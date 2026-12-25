# 07 — From one pod to the cluster to the cloud account

> **Prerequisites:** [`kubernetes/07`](../kubernetes/07-authentication-authorization.md) (service accounts, RBAC),
> [`01-ssrf-to-cloud-account-takeover.md`](01-ssrf-to-cloud-account-takeover.md) (metadata credentials).
> **Feeds into:** [`kubernetes/28`](../kubernetes/28-runtime-security-and-policy.md),
> [`kubernetes/29`](../kubernetes/29-pod-sandboxing.md).
>
> **THESIS:** most cluster takeovers don't need a kernel exploit. They use **permissions someone granted on purpose**: a service
> account that can create pods, a node role every pod can borrow, a controller that reads all secrets. Assume any pod can be hijacked and
> ask what the *API server*, the *node* and the *cloud* would each do for it.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Four exits from a pod](#1-four-exits-from-a-pod)
2. [Exit one: the Kubernetes API](#2-exit-one-the-kubernetes-api)
3. [Case study: IngressNightmare, 2025](#3-case-study-ingressnightmare-2025)
4. [Exit two: the node's cloud role](#4-exit-two-the-nodes-cloud-role)
5. [Exit three: escaping the container](#5-exit-three-escaping-the-container)
6. [Exit four: the network](#6-exit-four-the-network)
7. [Breaking the chain](#7-breaking-the-chain)
8. [Detecting it](#8-detecting-it)
9. [Check your own cluster](#9-check-your-own-cluster)
10. [Anti-patterns](#10-anti-patterns)
11. [Interview questions](#11-interview-questions)
12. [Sources](#sources)

---

## Start here — the whole chapter in plain words

A pod is a room in a hotel. Breaking into one room shouldn't give access to the others. But look at what's often in the room: a staff key card on the desk (the service
account token), a phone that reaches the front desk (the API server), and a door to the service corridor (the node).

If the front desk accepts the card and obeys "please prepare a new room, with all the walls removed", nobody has to break a wall. The key card was enough.

---

## 1. Four exits from a pod

```
                 ┌── API server      with the pod's service account token
hijacked pod ────┼── node            by escape, or by asking the API for a privileged pod
                 ├── cloud           with the node's role, through the metadata service
                 └── other services  over a flat pod network
```

Each is independent, so each needs its own control. A cluster with perfect RBAC and an open metadata endpoint is still one step from the cloud account.

---

## 2. Exit one: the Kubernetes API

By default a pod gets a service account token mounted at a well-known path. What it's worth depends on RBAC. The Kubernetes documentation lists permissions that amount to privilege
escalation, and many look modest:

| Permission | Why it's more than it seems |
|---|---|
| `create pods` (or deployments, jobs) | The new pod can run as **any service account in the namespace** and mount any secret there |
| `list` or `watch secrets` | The list response includes the **contents**, not just names |
| `create serviceaccounts/token` | Issue tokens for other accounts |
| `get nodes/proxy` | Reaches the kubelet API, which can run commands in pods. Bypasses audit logging and admission |
| `escalate`, `bind` on roles | Skip the check that stops you granting rights you don't have |
| `impersonate` | Act as another user or group |
| Edit webhooks | See or change every object that passes through admission |
| Create `PersistentVolume` | Can define a `hostPath` volume: the node's filesystem |
| `patch namespaces` | Change the Pod Security label, then run a privileged pod |

So **the namespace is the real unit of trust**. If a CI deployer and a payment service share a namespace, the deployer can act as the payment service.

Typical chain: an RCE in a web app → the token belongs to a service account that a Helm chart bound to a broad ClusterRole → create a pod with `hostPath: /` → read other pods' tokens on that node → repeat until one is cluster admin.

---

## 3. Case study: IngressNightmare, 2025

> **CVE-2025-1974, March 2025, CVSS 9.8.** Anything on the pod network could take over many clusters, with no credentials.

| Link | What it relied on |
|---|---|
| 1 | The ingress-nginx **admission webhook** listened on the pod network and didn't authenticate callers, though only the API server should call it |
| 2 | It rendered an NGINX configuration from the submitted Ingress object and ran a validation on it. Related bugs allowed injecting directives, which led to code execution **in the controller** |
| 3 | In a default installation, the controller's service account can read **all secrets in the cluster** |

Link 3 decided the severity. The bug gave code execution in one pod. The permission turned it into the cluster. Exposure to the internet wasn't needed: any foothold (an SSRF, chapter 01) was enough.

Fixed in 1.11.5 and 1.12.1. The larger point came later: the project was **retired on 24 March 2026** and gets no further security fixes. If you still run it, the next vulnerability won't have a patch. Moving to Gateway API or
another maintained controller is a security task. *Unmaintained but working* is a state your inventory should show.

---

## 4. Exit two: the node's cloud role

Every pod on a node can try the node's metadata service. If it answers, the pod gets the **node's** cloud role, regardless of its own identity. Node roles can typically pull every image, attach volumes and describe the network.

Giving pods their own identity (IRSA or EKS Pod Identity, GKE Workload Identity, Azure Workload ID) doesn't close this by itself. AWS states it plainly: pods can still inherit the instance profile unless you block it. You need both.

| Platform | Default to check |
|---|---|
| EKS managed node groups, AL2023 and Bottlerocket AMIs | IMDSv2, but hop limit **2**: pods can reach it |
| Karpenter's default `EC2NodeClass`, EKS Auto Mode | Hop limit **1**: pods on the pod network can't |
| `hostNetwork: true` pods | Always reach it, whatever the hop limit |
| GKE | Workload Identity replaces the metadata server for pods, if enabled on the node pool |

If one component needs metadata (some CSI drivers do), run *that* on the host network. Don't raise the limit for every pod.

---

## 5. Exit three: escaping the container

A container is a process with a restricted view of a shared kernel. There are three ways out, from most to least common:

**1. It was never closed.** `privileged: true`, `hostPath`, `hostPID`, or a mounted container runtime socket. No exploit is required. These are frequently found in monitoring agents, CI runners building images, and Helm charts nobody read.

**2. Runtime bugs.** They recur, so plan for them:

| Bug | Lesson |
|---|---|
| runc "Leaky Vessels", CVE-2024-21626 (January 2024) | A leaked file descriptor gave access to the host filesystem |
| runc CVE-2025-31133, -52565, -52881 (November 2025) | Races around mounts during container setup |
| NVIDIA Container Toolkit, CVE-2025-23266 (July 2025) | A hook running with host privileges **honoured an environment variable set by the image**. GPU nodes often serve many customers |

**3. Kernel bugs.** They exist, and seccomp and dropped capabilities remove many of the reachable ones.

If you run **other people's code** (CI for customers, notebooks, AI-generated code), a shared kernel isn't a sufficient boundary. Use gVisor, Kata or microVMs ([kubernetes/29](../kubernetes/29-pod-sandboxing.md)).

---

## 6. Exit four: the network

By default every pod can connect to every other pod, in every namespace. Attackers look for services that assumed "internal" means "trusted": Redis and Elasticsearch without a password, admin dashboards, debug and profiling endpoints, the webhook from §3, and
internal APIs that trust an `X-User-Id` header (chapter 03 §4).

---

## 7. Breaking the chain

In order of value for effort:

**1. No token unless needed.** Most application pods never call the API:

```yaml
apiVersion: v1
kind: ServiceAccount
metadata: { name: web }
automountServiceAccountToken: false
```

**2. Block node metadata from pods** (hop limit 1), and use per-workload cloud identity.

**3. Pod Security `restricted`** on application namespaces. It closes the first category in §5:

```yaml
metadata:
  labels:
    pod-security.kubernetes.io/enforce: restricted
```

**4. Default-deny NetworkPolicy**, both directions, including egress:

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: { name: default-deny }
spec:
  podSelector: {}
  policyTypes: [Ingress, Egress]
```

Then allow what each app needs, starting with DNS. Your CNI must enforce policies; some silently don't.

**5. Split namespaces by trust**, not by team convenience.

**6. Keep powerful controllers away from risky workloads.** Dedicated nodes for components with cluster-wide secret access. A node compromise exposes the tokens of whatever runs beside it.

**7. Restrict the kubelet and API server** to known networks, and patch nodes by replacing them often.

| Control | API | Node role | Escape | Network |
|---|---|---|---|---|
| No automounted token | ✔ | – | – | – |
| Hop limit 1 | – | ✔ | – | – |
| Pod Security restricted | – | – | ✔ (misconfig) | – |
| Default-deny network | limits | – | – | ✔ |
| Sandboxed runtime | – | – | ✔ | – |

---

## 8. Detecting it

- **`SelfSubjectRulesReview` or `SelfSubjectAccessReview` from an application's service account.** Apps don't ask "what can I do?" Intruders ask first.
- **A service account used from an IP that isn't a pod's**, or with an unusual user agent.
- **Secret `list` cluster-wide** by anything other than known controllers.
- **New pods with `hostPath`, `privileged` or `hostPID`**, and new ClusterRoleBindings.
- **A shell started in a container that has never had one.**

You need API audit logging at `Metadata` level for secrets, and `RequestResponse` for RBAC changes. Managed clusters often have it off by default.

---

## 9. Check your own cluster

```bash
# What can a pod with no account of its own do? And who is cluster admin?
kubectl auth can-i --list --as=system:serviceaccount:default:default
kubectl get clusterrolebindings -o json | jq -r '.items[]
  | select(.roleRef.name=="cluster-admin") | .metadata.name, (.subjects // [] | map(.kind+"/"+.name))'
```

```bash
# Pods with a direct way out
kubectl get pods -A -o json | jq -r '.items[]
  | select(.spec.hostNetwork or .spec.hostPID
      or any(.spec.containers[]; .securityContext.privileged)
      or any(.spec.volumes[]?; .hostPath)) | .metadata.namespace+"/"+.metadata.name' | sort -u
```

```bash
# Can an ordinary pod reach node metadata? A timeout is the answer you want.
kubectl run imds-check --rm -it --restart=Never --image=curlimages/curl -- \
  curl -sS -m 3 -X PUT http://169.254.169.254/latest/api/token \
  -H "X-aws-ec2-metadata-token-ttl-seconds: 60"
```

```bash
# Still on the retired ingress controller?
kubectl get pods -A --selector app.kubernetes.io/name=ingress-nginx
```

For each hit, write down *why*. "The chart did that" means nobody decided.

---

## 10. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| Permissions on the `default` service account | Every pod in the namespace has them | One account per workload |
| "It only has `create pods`" | It has everything in the namespace | Treat as namespace admin |
| Per-pod cloud roles, node metadata left open | The pod uses the node's role | Do both |
| Installing charts without reading their RBAC | Unknown cluster admins | Render and review ClusterRoles |
| Webhooks and dashboards without authentication | Any pod is an admin | mTLS and network policy |
| Mounting the Docker socket for builds | Root on the node | Rootless BuildKit, or a remote builder |

---

## 11. Interview questions

**Q1. An attacker has RCE in a pod. What decides whether they get the cluster?**
The service account's permissions, whether node metadata is reachable, whether the pod spec leaves host access open, and what is reachable on the network. The escape bug is often unnecessary.

**Q2. Why is `create pods` close to admin of a namespace?**
The creator picks the service account and the mounted secrets. Without Pod Security enforcement they can also pick host access, which makes it close to node admin.

**Q3. Are namespaces a security boundary?**
For API permissions, mostly, if RBAC is careful. Not for the kernel, and not for the network without policies. For hostile tenants use separate clusters or sandboxed runtimes ([kubernetes/25](../kubernetes/25-multi-tenancy.md)).

**Q4. What made IngressNightmare critical, the injection or the RBAC?**
Both links were needed. The injection gave code execution; cluster-wide secret access made it a cluster takeover. Fixing either would have reduced it drastically.

---

## Sources

- Kubernetes, *Role Based Access Control Good Practices*: https://kubernetes.io/docs/concepts/security/rbac-good-practices/
- Kubernetes blog, *Ingress-nginx CVE-2025-1974*: https://kubernetes.io/blog/2025/03/24/ingress-nginx-cve-2025-1974/
- Wiz, *IngressNightmare*: https://wiz.io/blog/ingress-nginx-kubernetes-vulnerabilities
- Kubernetes, *Ingress NGINX: Statement from the Steering and Security Response Committees*: https://kubernetes.io/blog/2026/01/29/ingress-nginx-statement/
- AWS, *EKS Best Practices: Identity and Access Management*: https://docs.aws.amazon.com/eks/latest/best-practices/identity-and-access-management.html
- runc security advisories: https://github.com/opencontainers/runc/security/advisories
- NVD, CVE-2025-23266: https://nvd.nist.gov/vuln/detail/CVE-2025-23266
