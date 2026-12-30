<div align="center">

# System Design Notes

**System design from the internals up.**<br>
The layer below the interview guides: how CPython, storage engines, Kubernetes and
telemetry pipelines actually work, plus labs where you predict, break, and measure.

[![Read online](https://img.shields.io/badge/read-online-4051b5?style=flat-square)](https://harut8.github.io/system-design/)
[![Stars](https://img.shields.io/github/stars/Harut8/system-design?style=flat-square)](https://github.com/Harut8/system-design/stargazers)
[![License: CC BY-SA 4.0](https://img.shields.io/badge/notes-CC%20BY--SA%204.0-lightgrey?style=flat-square)](LICENSE)
[![Code: MIT](https://img.shields.io/badge/code-MIT-lightgrey?style=flat-square)](LICENSE-CODE)

**📖 [harut8.github.io/system-design](https://harut8.github.io/system-design/)**: searchable, dark mode, works on mobile

</div>

---

Most system design material stops at the whiteboard: "put a cache here, shard there."
These notes go one layer down, to the mechanisms that decide whether that box diagram
survives production. Why an `UPDATE` in Postgres is really an `INSERT`. What the kubelet does
between `kubectl apply` and a running container. Where the GIL is actually dropped. Why
your p99 alert pages at 3 a.m. for nothing.

- **250+ chapters across 10 tracks**, from CPU caches to RAG evaluation, written from primary sources (papers, source code, RFCs)
- **Labs for every track**: predict a number, measure it on your laptop with Docker, then break something on purpose
- **42 design problems** with full solutions, and **reference implementations at four scales** (10k → 100k → 1m → 10m)
- Spaced-repetition questions at the end of each lab section (redo after a day, a week, a month)

## Start here

| If you want to… | Read in this order |
| --- | --- |
| **Prepare for a system design interview** | [Interview prep](INTERVIEW-PREP.md) (formats, levels, question bank) → [System design guide](SYSTEM-DESIGN-GUIDE.md) → [API design](solutions/api-design-patterns.md) → [Caching](distributed-systems/08-caching-strategies-and-patterns.md) → [Sharding](distributed-systems/10-sharding-and-consistent-hashing.md) → then work the [design problems](tasks/README.md) |
| **Understand databases for real** | [Mental model](databases/MENTAL_MODEL.md) → [Storage engines](databases/01-storage-engine-fundamentals.md) → [Transactions](databases/05-transactions-and-concurrency.md) → [LSM trees](databases/13-lsm-trees-and-compaction.md) → [WAL](databases/14-write-ahead-log-internals.md) |
| **Go from Kubernetes user to Kubernetes operator** | [Linux primitives](kubernetes/00-linux-primitives-for-containers.md) → [etcd](kubernetes/04-etcd-internals.md) → [API server](kubernetes/05-kube-apiserver-internals.md) → [Scheduler](kubernetes/09-kube-scheduler-internals.md) → [Kubelet](kubernetes/10-kubelet-internals.md) |
| **Own reliability / on-call** | [SRE mental models](sre-observability/00-mental-models.md) → [OpenTelemetry](sre-observability/02-opentelemetry-deep-dive.md) → [Alerting](sre-observability/12-alerting.md) → [SLO engineering](sre-observability/13-slo-engineering.md) → [On-call](sre-observability/14-on-call.md) |
| **Run GPU / LLM infrastructure** | [GPU mental models](gpu-observability/00-mental-models.md) → [DCGM exporter](gpu-observability/02-dcgm-exporter-deep-dive.md) → [Utilization efficiency](gpu-observability/05-gpu-allocation-and-utilization-efficiency.md) → [LLM inference](gpu-observability/14-llm-inference-observability.md) |
| **Build RAG that holds up in production** | [RAG mental models](ai-rag/00-mental-models.md) → [Chunking](ai-rag/02-chunking-and-document-processing.md) → [Hybrid retrieval](ai-rag/04-retrieval-hybrid-and-reranking.md) → [Evaluation](ai-rag/08-evaluation-methodology.md) |
| **Get authentication and authorization right (incl. AI agents and MCP)** | [Identity mental models](identity/00-mental-models.md) → [OAuth and PKCE](identity/04-oauth2-foundations-and-flows.md) → [OIDC](identity/05-openid-connect.md) → [Storing tokens](identity/08-storing-credentials-and-tokens-at-rest.md) → [MCP authorization](identity/13-mcp-and-agent-protocol-authorization.md) → [Agent identity](identity/14-agent-identity-delegation-registries-and-gateways.md) |
| **Protect your app from real-world attacks** | [Attack chains](security/00-thinking-in-attack-chains.md) → [SSRF to cloud](security/01-ssrf-to-cloud-account-takeover.md) → [Access control](security/04-access-control-logic-and-races.md) → [Passkeys, OTP and login flows](security/08-passkeys-otp-and-login-flows.md) → [Supply chain](security/06-ci-cd-and-package-supply-chain.md) → [90-day plan](security/12-breaking-the-chain.md) |
| **Know what your Python actually does** | [CPU execution model](python-mastery/00-cpu-execution-model.md) → [Refcounting](python-mastery/15-refcounting-and-ownership.md) → [Eval loop](python-mastery/20-eval-loop.md) → [The GIL](python-mastery/24-the-gil.md) → [Free-threading](python-mastery/26-free-threading.md) |

## Contents

| Track | What it covers | Chapters |
| --- | --- | --- |
| [`python-mastery/`](python-mastery/README.md) | CPU execution model, caches, virtual memory, allocators, syscalls, then CPython internals: refcounting, eval loop, GC, the GIL, free-threading, asyncio | 30 |
| [`databases/`](databases/MENTAL_MODEL.md) | Storage engines, encoding formats, access methods, query engines, transactions, B-trees and LSM-trees, WAL, vector search, data lake and lakehouse | 25 |
| [`distributed-systems/`](distributed-systems/README.md) | System models and CAP/PACELC, replication and consistency, consensus, sagas/outbox/idempotency, sharding, streaming, resilience and load control, multi-region, production debugging, disaster recovery | 17 |
| [`kubernetes/`](kubernetes/ROADMAP.md) | Linux primitives, etcd, API server, scheduler and kubelet internals, CNI/Cilium/eBPF, CSI, operators, multi-tenancy, supply-chain security | 46 |
| [`k8s-learn/`](k8s-learn/README.md) | Hands-on Kubernetes task sheets with manifests | 14 |
| [`sre-observability/`](sre-observability/ROADMAP.md) | OpenTelemetry, instrumentation, telemetry storage and query layers, SLO engineering, on-call, cardinality and cost | 47 |
| [`gpu-observability/`](gpu-observability/README.md) | DCGM internals, GPU cluster telemetry, utilization efficiency, failure detection, LLM inference and training observability | 23 |
| [`ai-rag/`](ai-rag/README.md) | Embeddings, chunking, vector indexes, hybrid retrieval and reranking, evaluation methodology, agents and orchestration, MCP and A2A, agent security, streaming and WebSockets, agent interfaces, voice, browser agents, deep research, coding agents, reasoning effort, inference engines, AI regulation, on-device models, scheduled agents, synthetic data, agent payments, image and video generation, plus labs | 49 + labs |
| [`identity/`](identity/README.md) | AuthN/AuthZ end to end: passwords and passkeys, sessions, JWT/JWKS, OAuth 2.x and PKCE, OIDC, `.well-known` discovery, hardening (PAR, DPoP, token exchange, FAPI), credential and token storage, SAML/SCIM, RBAC/ReBAC/policy engines, workload identity (mTLS, SPIFFE), MCP and A2A authorization, agent identity, registries and gateways, human-in-the-loop, Okta/Auth0/Entra/Keycloak mapped to protocols | 19 + labs |
| [`security/`](security/README.md) | How real breaches are chained and how to break the chain: SSRF, browser, HTTP parsing, access control, supply chain, Kubernetes, passkey and OTP bypasses, SaaS tokens, AI agents, cloud. Recent cases from banks, crypto, password managers, the kernel and libraries, lessons from bug bounties and public archives, and anti-patterns of hashing, signing, caching and password checks, MCP servers, API keys, internal service secrets and webhooks. Injection, GraphQL and WebSockets, files, multi-tenancy, privacy leaks, abuse and cost attacks, browser and framework edges, with a [coverage map of 345 topics](security/COVERAGE.md). Built on [130+ public incidents](security/INCIDENTS.md), each with checks for your own app | 29 + labs |
| [`tasks/`](tasks/README.md) · [`solutions/`](solutions/README.md) | 42 interview-style design problems, Mid to Staff level, each with a full solution and an interview kit | 42 |
| [`implementation/`](implementation/) | Runnable reference implementations of the same design at 10k, 100k, 1m and 10m scale (FastAPI, Postgres, Redis, Docker Compose) | 4 designs |
| [`primitives/`](primitives/README.md) | The reusable decisions extracted from the worked solutions, so the next design costs less than the last | — |
| [`INTERVIEW-PREP.md`](INTERVIEW-PREP.md) | How interviews work in 2026, what each level is judged on, a study order, and a question bank marked with what this site covers | — |
| [`SYSTEM-DESIGN-GUIDE.md`](SYSTEM-DESIGN-GUIDE.md) | Cross-cutting reference tying the tracks together | — |

### Labs

Every track has a `LABS.md` of learn-by-doing tasks, one section per chapter. Each task asks you to
predict a result before measuring it, break something on purpose, and end with a number you can check.
Each section closes with three closed-book questions to redo after a day, a week and a month, and each
sheet ends with multi-day capstones. They run on a laptop with Docker; anything paid is marked optional.

[databases](databases/LABS.md) · [distributed-systems](distributed-systems/LABS.md) ·
[python-mastery](python-mastery/LABS.md) · [kubernetes](kubernetes/LABS.md) (with [`k8s-learn/`](k8s-learn/README.md) for the API basics) ·
[sre-observability](sre-observability/LABS.md) · [ai-rag](ai-rag/LABS.md) · [gpu-observability](gpu-observability/tasks.md) ·
[identity](identity/LABS.md) · [security](security/LABS.md)

## Building the site locally

The notes are plain Markdown and readable straight from the repository. The
site build is only needed to preview the published HTML.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-docs.txt

./scripts/stage-docs.sh   # collect the topic dirs into .docs-build/
mkdocs serve              # http://127.0.0.1:8000
```

`scripts/stage-docs.sh` copies the tracked Markdown into a single tree so
MkDocs has one `docs_dir`, keeping the relative layout intact so the
cross-links between tracks still resolve. Re-run it after adding or renaming
files. Publishing happens automatically on push to `main` via
[`.github/workflows/pages.yml`](.github/workflows/pages.yml).

## Contributing

Found a wrong number, a broken lab, or an explanation that doesn't land? Open an issue or a pull
request. See [CONTRIBUTING.md](CONTRIBUTING.md). Fixes with a source (paper, source line, docs
link) are merged fastest.

If these notes saved you an afternoon, a ⭐ helps other engineers find them.

## License

The notes are licensed under [CC BY-SA 4.0](LICENSE): share and adapt them with attribution,
under the same license. Code (`implementation/`, `ai-rag/labs/`, `security/labs/`, and other source files) is
[MIT](LICENSE-CODE).
