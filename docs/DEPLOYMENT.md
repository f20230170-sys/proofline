# Phase 6.5 · Local deployment and verification

For the native PostgreSQL review use `bash run.sh --demo` (see [prerequisites](../README.md)).
Normal `bash run.sh` without flags uses persistent PostgreSQL and is the native launcher
for the [opt-in Groq reader](LOCAL_READING.md#groq). See [Groq on Docker](#groq-on-docker) for the separate opt-in stack. The three offline Compose profiles are
local-only and never forward hosted reader keys. Use **lightweight** only for the
legacy SQLite compatibility walkthrough. For the full advisory path switch to **recommended**. For reader comparisons reserve **evaluation** for a separate ledger. All examples are for synthetic data on one trusted machine. The three offline stacks use disposable local sign-in. Do not put a public tunnel in front of them.

| Mode | Runtime | Models and route | What it demonstrates |
| --- | --- | --- | --- |
| Lightweight | SQLite, API with one embedded worker | Native PDF text and Tesseract, no generative or embedding calls | Sign-in, isolation, 30 controls, approvals, exceptions, receipts and audit on a modest laptop. |
| Recommended | PostgreSQL with pgvector, API, external worker, private Ollama | Tesseract, optional one local NuExtract proposal on uncertainty, BGE and GLiNER advice | Recovery, semantic PO search and dated policy evidence with local inference. |
| Evaluation | Same topology, separate project, ledger and credentials | Mobile PP-OCR on scans and one selected text **or** image arm | Compare latency and holds on the same synthetic source. This is not a hosted-model benchmark. |

## Mac quick start

Stop any other listener on port 8000 first. From a configured checkout, **no Docker or weights needed**:

~~~bash
bash run.sh --lightweight
~~~

Open http://127.0.0.1:8000 and click **Log in**. Anyone on this machine can enter the synthetic north / asha workspace in this mode. Use `--teams` for individual keys and separate submitter and reviewer accounts. A fresh SQLite ledger and identities are created each run. This explicitly disables even inherited model switches. Existing `--demo` (single user), `--teams` (named, optional local readers) and model probes are still available. Use native `--teams` with the [reader](LOCAL_READING.md) and [retrieval](RETRIEVAL.md) settings for Metal-backed Ollama on Apple silicon. This is a useful native option on a 16 GB Mac with limited disk space, not a PostgreSQL deployment.

## Docker Desktop or Docker Engine with Compose v2

Run one profile at a time. From the repository root, with Docker running and Python available:

~~~bash
bash deploy.sh lightweight up
bash deploy.sh lightweight check
bash deploy.sh lightweight smoke
bash deploy.sh lightweight stats
bash deploy.sh lightweight down
~~~

- **up** builds and waits for the selected stack. First use needs public dependencies, substantial free space for AI images and already installed model files for the larger profiles. No model downloads at app startup. The script creates distinct synthetic identities at `.demo/<profile>.people.json` and random settings at `.demo/<profile>.env` with owner-only permissions. Use the corresponding local key on the sign-in page. Never send the file, sign-in key, full Compose config, inspect output or settings to a reviewer. Named deployment startup fails without a valid directory. Clear the previous browser session when switching profiles.
- **check** requires worker readiness and inspects the selected runtime in the worker. It checks English Tesseract, optional OCR package metadata, the two verified snapshot digests and Python distributions and the exact installed numind/nuextract3:Q4_K_M tag via a loopback GET. The probe does not generate, pull, or test model quality. It exits nonzero on missing or unreachable dependencies. An incomplete preflight can leave services up. Check paths, CPU image compatibility, memory and the tag, then rerun check. Never bypass an evidence hold to make the demo pass.
- **smoke** explicitly writes four synthetic invoices. Run once before submitting anything, only on a fresh demo. It checks the anonymous 401, then 01 approved, 02 review, 03 approved and 06 duplicate rejected in order, one line allocation per approval and a second company's 404 for each ID. It stops on an unexpected outcome or nonempty first company. It does not approve tasks by hand, reset the database or send external messages.
- **stats** samples running containers. Capture this during the workload in a second terminal, including Ollama and PostgreSQL. **down** stops the project, preserving volumes. Never use down -v or delete keys to reset an existing ledger. Keep the original matching credentials and data together. No existing single-user volume is reused automatically. Do not mix API and worker versions or sign-in files against one database.

### Additional prerequisites for recommended and evaluation

Install and verify [GLiNER](SYSTEM_ONE.md), [BGE](RETRIEVAL.md) and [the exact Ollama tag](LOCAL_READING.md) locally first. The bind sources default to the two documented cache directories and `$HOME/.ollama/models`. Override with absolute paths via `PROOFLINE_DECIDE_DIR`, `PROOFLINE_BGE_DIR` and `OLLAMA_MODELS` in the launching shell. Mount only trusted synthetic-demo models. The Docker build installs isolated Linux dependencies, not the host Python environments. The worker and Ollama share a network namespace. Ollama listens on private loopback with cloud features disabled and read-only manifests and blobs. There is no host Ollama port, proxy, remote reader or connection to the Mac daemon. Override the sidecar image tag with `PROOFLINE_OLLAMA_VERSION` if your compatible image differs. This CPU path may be substantially slower than Mac-native inference.

~~~bash
bash deploy.sh recommended up
bash deploy.sh recommended smoke
bash deploy.sh recommended down

# Evaluation uses one selected reader. For a separate image trial set
# EVALUATION_READER=nuextract3-image before starting the evaluation project.
bash deploy.sh evaluation up
bash deploy.sh evaluation smoke
bash deploy.sh evaluation down
~~~

A prior profile's cached extraction is not evidence of a new inference. For arm comparisons use the [held-out protocol](MARLIN.md) and fresh disposable stores. Never compare the four smoke timings as competing models or imply that a clean invoice invoked every model. Heavy profile images, Ollama manifests, ARM64 wheels and optional integration imports still need verification on the target machine.

## Responsibilities and controls

- FastAPI verifies named identities and workspace access. A missing key cannot fall back to a local manager. One embedded worker is sufficient for the lightweight ledger. Recommended and evaluation use the same pipeline in a separate worker. PostgreSQL bootstrap owns the extension. The application role can migrate its own tables without being a superuser. Only the web port is published on loopback during ordinary operation. Docker administrators can inspect local environment variables. These disposable credentials are not suitable for public hosting.
- LangGraph owns invoice state, retries, review pauses and recovery. The rule engine and transaction boundary own posting, duplicate checks, remaining quantities, reviewer authority and audit. Advisory results never authorise a posting. A retry or replay must not create a second allocation.
- n8n remains optional via the existing automation profile. It transports intake and permitted notifications, never owns the ledger or reimplements the decision graph. [Offline walkthrough](AUTOMATION.md). Shared notification URLs are blocked in named workspaces. No hosted provider, outbound automation, tracing sink or mailbox is forwarded from the host. Outside these local profiles, remote Jev matching now needs explicit opt-in in addition to a credential. Separate approval is still required for paid comparisons or delivery.
- `GET /health` checks SQL connectivity. `GET /ready` additionally expects a recent worker signal for every configured company. It returns 503 on missing, future or stale signals or database errors and discloses no tenant names or model paths. A signal is written every 15 seconds between jobs, with a 90-second freshness window. A persisted signal can lag a stopped worker or a restart, and a long job can temporarily exceed this window. This is a service-level check, not a per-process guarantee. Inspect the authenticated automation health report for queue and stale-lease counts. Never retry an approval or reset a ledger based only on a failed probe.

## Verification record

One Linux x86-64 run per profile, starting uvicorn and where applicable a separate Python worker against fresh databases. PostgreSQL 16.2 with vector in temporary cluster. Installed local checkpoints, no provider keys. Each row used the same four synthetic decisions and verified company isolation. Time to ready starts at API launch with database already available. RSS is a sampled sum for API, worker and their child processes every 100 ms. It can double count shared memory and excludes PostgreSQL, Ollama, Docker and the browser. These numbers are not laptop memory requirements.

| Profile | Ready (s) | Sampled peak application RSS (MiB) | Smoke |
| --- | ---: | ---: | --- |
| lightweight | 1.66 | 170.6 | 4/4 |
| recommended | 2.87 | 4021.5 | 4/4 |
| evaluation | 2.92 | 4094.5 | 4/4 |

These checks used local processes. Docker Engine was unavailable. No container build, Compose service start, resource measurement inside containers, native Mac run or public deployment is implied. CI is configured to validate the Compose inputs and exercise lightweight on the next eligible run. For the other two, record host architecture, available memory, image versions, preflight, cold and warm timings, stats and the four outcomes separately. The local mobile scan, Ollama text/image and live pgvector retrieval probes are separate checks.

Separate offline probes used the installed mobile reader on one synthetic scan (review, zero generative calls) and GLiNER + BGE with pgvector on a fresh restricted-role database using the deployment SQL. The integration test returned the expected top citation for six of six synthetic queries. This is a compatibility check, not independent accuracy evidence. YAML parsing and a CLI stub checked service layouts and command selection without a Docker daemon.

## Groq on Docker

Use this standalone stack only on your own Mac, never for public hosting. It runs
the demo identity on loopback with the worker inside the API, Tesseract, GLiNER,
BGE and a separate persistent PostgreSQL database. No Ollama, named logins or
access to the native ledger. The [Groq data and cost boundary](LOCAL_READING.md#groq)
applies: eligible invoices can send printed values to Groq and may incur charges.

Use the same shell as your native run, with GROQ_API_KEY exported and the two
[model snapshots](RETRIEVAL.md) installed. Do not paste secrets in chat, save
them in the repository or pass them as command arguments.

~~~bash
bash groq.sh up
bash groq.sh check
bash groq.sh stats
bash groq.sh down
~~~

Open http://127.0.0.1:8001 after startup. The check verifies worker readiness,
OCR and model files without calling Groq or submitting invoices. Stats shows
current container usage, not peak memory. Keep the ignored .demo/groq.env
database credentials with the corresponding volume. Down retains the volume.
The API reads the Groq key from a runtime Compose secret, not a build argument.
