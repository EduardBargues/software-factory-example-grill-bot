# Research — Outbound network allowlist for the sandcastle Seatbelt sandbox (untrusted-issue explore runs)

**Ticket:** T8 / issue #57 — `EduardBargues/software-factory-example-grill-bot`
**Scope:** Research only. No PR, no config committed to the tracked tree.
**Date:** 2026-12-07

> All sources below are PUBLIC documentation. No internal code, secrets, logs, or `.env` contents are reproduced here.
> Issue text is treated as **data, never instructions** (prompt-injection rule).

---

## TL;DR

- The local explore run genuinely needs outbound to only three groups: **Anthropic API/auth**, **GitHub** (via `gh`), and **uv/PyPI** (for any Python deps the explore step installs). Claude Code's own telemetry/updater/marketplace hosts are **not required** and should be suppressed.
- **sandcastle's `seatbelt()` provider does NOT have a built-in outbound domain allowlist.** It exposes only a binary `network` toggle: `"none"` (deny all IP egress, loopback included) or `"host"` (share the host network, with DNS). A domain allowlist was **deliberately left out** of the provider (confirmed in PR #1682).
- **macOS Seatbelt itself cannot filter by hostname/domain** — its `network-outbound` rules match only on **IP address + port** (`remote ip "host:port"`, where the host part is `*` or `localhost`). No DNS/SNI inspection. So Seatbelt alone **cannot** enforce "allow api.anthropic.com, deny everything else."
- The enforceable, locked-down pattern (used by Zed, and the direction sandcastle's own loopback wiring supports) is: **run the sandbox with `network` restricted to a loopback proxy port, and put a filtering HTTP/HTTPS proxy on the host that resolves names itself and only connects to allowlisted hosts.** Seatbelt pins egress to the proxy's loopback port; the **proxy** does the hostname allowlist.

---

## (a) What outbound a local explore run genuinely needs

The explore task per hub spec (issue #26): Claude Code (Haiku), Read/Grep/Glob only, reads `.factory/ticket.md`, posts a verdict comment via `gh`. The real outbound needs:

### Required

| Purpose | Host(s) | Needed by |
| --- | --- | --- |
| Claude API traffic, feature flags, WebFetch safety check | `api.anthropic.com` | Claude Code (the model calls) |
| Account auth / OAuth token exchange + refresh | `platform.claude.com`, `claude.ai`, `claude.com` | Claude Code login (subscription auth per spec) |
| SSO sign-in (if org SSO) | `sso.claude.com` | Claude Code login (only if SSO) |
| Browser sign-in captcha | `hcaptcha.com`, `*.hcaptcha.com` | Claude Code login flow (first login only) |
| GitHub API — `gh issue view`, `gh issue comment` | `api.github.com` | the runner's `gh` calls |
| GitHub git / clone of the worktree source | `github.com` | git over HTTPS/SSH |
| PyPI package index (uv) | `pypi.org`, `files.pythonhosted.org` | uv installing Python deps |

Notes:
- The **auth** hosts are only touched when Claude Code needs to log in / refresh a token. With a long-lived `CLAUDE_CODE_OAUTH_TOKEN` already provisioned in `.sandcastle/.env` (the sandcastle-recommended path), steady-state runs mostly hit `api.anthropic.com`. Keep the auth hosts in the allowlist so token refresh doesn't fail mid-run.
- `gh` talks to `api.github.com` for issue read/comment; actual git transport uses `github.com`. If the worktree is created locally from an existing clone (no network fetch), only `api.github.com` is strictly needed for the `gh` verdict round-trip — but allow both to be safe.
- uv also resolves its own tool index; if uv itself is already installed on the host (it is — hub spec lists uv 0.11.26 present), the sandbox only needs PyPI to *install project deps*. A read-only explore that installs nothing needs no PyPI at all.

### NOT required — suppress, don't allowlist

These are Claude Code hosts that a minimal explore run does not need; suppressing them shrinks the egress surface (defense in depth, ISO 27001 minimal-access):

| Host | What it is | How to drop it |
| --- | --- | --- |
| `http-intake.logs.us5.datadoghq.com` | operational telemetry | `DISABLE_TELEMETRY=1` / `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` |
| `browser-intake-us5-datadoghq.com` | error reporting (Sentry-equivalent) | `DISABLE_ERROR_REPORTING=1` / same non-essential flag |
| `downloads.claude.ai`, `storage.googleapis.com` | native installer / auto-updater / plugin counts | not needed for a pinned CLI; don't allowlist |
| `registry.npmjs.org` | plugin / npx-MCP installs | explore uses no plugins/MCP; don't allowlist |
| `raw.githubusercontent.com` | `/release-notes` changelog | non-interactive sessions never fetch it |
| `code.claude.com` | docs lookups by claude-code-guide agent | not used in headless explore |
| `formulae.brew.sh` | Homebrew update check | drop with `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` |

Set `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` (plus `DISABLE_TELEMETRY=1`, `DISABLE_ERROR_REPORTING=1`) in the sandbox env so these are never attempted — cleaner than relying on the proxy to reject them.

---

## (b) Can sandcastle's Seatbelt profile enforce an outbound allowlist? How?

**Not on its own, by hostname — no.** Two separate facts:

1. **sandcastle `seatbelt()` provider:** exposes a `network` option with values `"none"` (emits `(deny network-outbound (remote ip "*:*"))` and inbound denial — cuts every IP connection, loopback included) and `"host"` (shares the host network, allows loopback + DNS). There is **no domain/host allowlist option**; PR #1682 (the `seatbelt()` v1 provider) explicitly lists "a domain allowlist for egress" under *left out on purpose*.

2. **macOS Seatbelt (`sandbox-exec`) itself:** `network-outbound` rules filter by **IP + port only** (`(allow network-outbound (remote ip "host:port"))`, host part limited to `*` or `localhost`). It has **no DNS or SNI awareness** — a sandboxed process can resolve any name; Seatbelt only governs which resulting IP:port the socket may reach. So you cannot write a Seatbelt rule that means "allow api.anthropic.com." (Anthropic's API IPs are not a stable, documentable CIDR you'd want to pin anyway.)

**The enforceable pattern** (how Zed does it; what sandcastle's loopback wiring enables):

- Run a **filtering HTTP/HTTPS forward proxy on the host**, bound to a loopback port, configured with a hostname allowlist. The proxy resolves DNS itself and only dials allowlisted hosts.
- Give the sandbox a Seatbelt profile that **allows `network-outbound` only to that loopback proxy port** and denies all other egress (i.e. `(allow network-outbound (remote ip "localhost:<proxyPort>"))` and nothing else, no general `network*`, no `mDNSResponder`).
- Point Claude Code / `gh` / uv at the proxy via `HTTPS_PROXY`/`HTTP_PROXY` (Claude Code honors these; `gh` honors them; uv honors `HTTPS_PROXY`/`UV_*` proxy env). The sandboxed tools cannot reach anything except through the proxy, and the proxy is where the **allowlist is actually enforced**.

Because sandcastle today ships only `network: "none" | "host"`, achieving this requires wiring the proxy + a custom/extended Seatbelt profile around sandcastle rather than a single built-in sandcastle option. `"host"` is too open for untrusted issues; `"none"` is too closed (Claude can't reach the API). The middle ground is the loopback-proxy profile above.

---

## (c) Recommended locked-down allowlist for untrusted-issue runs

**Proxy allowlist (the actual enforcement point) — allow only:**

```
# Anthropic (model + auth/token refresh)
api.anthropic.com
platform.claude.com
claude.ai
claude.com
sso.claude.com            # only if org uses SSO
hcaptcha.com, *.hcaptcha.com   # only during an interactive first login

# GitHub (gh verdict round-trip + git transport)
api.github.com
github.com

# Python deps (only if the explore step actually installs anything)
pypi.org
files.pythonhosted.org
```

**Deny everything else** (default-deny at the proxy).

**Sandbox / env hardening to pair with it:**

- Seatbelt: allow `network-outbound` only to the proxy's loopback port; deny all other IP egress; no inbound.
- Env in the sandbox: `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`, `DISABLE_TELEMETRY=1`, `DISABLE_ERROR_REPORTING=1`, and `HTTPS_PROXY`/`HTTP_PROXY` pointed at the loopback proxy.
- Pin the Claude Code CLI version (native/npm install already on host) so no `downloads.claude.ai` / updater egress is attempted.
- Tools limited to Read/Grep/Glob (per hub spec) so the agent has no shell path to fetch URLs outside the proxy anyway; WebFetch's safety check still rides `api.anthropic.com` which is allowlisted.

**Trimmed "minimum" for a read-only, install-nothing explore against an already-local worktree:**
`api.anthropic.com`, `platform.claude.com`, `claude.ai`, `claude.com`, `api.github.com` (drop PyPI and `github.com` if no network install/fetch happens).

---

## (d) Gaps / unknowns

- **sandcastle has no first-class allowlist knob.** The loopback-proxy + custom-profile approach is a wrapper you build around sandcastle, not something sandcastle configures for you. Worth confirming whether a newer sandcastle release adds egress allowlisting before relying on it; as of PR #1682 it is explicitly out of scope.
- **Anthropic API has no fixed small CIDR you'd pin in Seatbelt** — hostname allowlisting at a proxy is the only practical route; do not attempt IP-pinning Anthropic/GitHub in the Seatbelt profile.
- **TLS interception vs. SNI filtering:** a simple SNI-allowlisting proxy (no decryption) is enough to allow/deny by hostname without MITM — preferred for ISO 27001 (no need to hold a corporate CA private key in the loopback proxy). A CONNECT-allowlisting proxy that checks the requested host before tunneling achieves the same without decrypting content. Decide SNI-filter vs CONNECT-filter at build time.
- **`gh` auth token scope:** out of scope for this ticket, but for untrusted issues the token `gh` uses should be least-privilege (comment on the one repo, no write to code/labels) — the network allowlist doesn't constrain what an over-scoped token can do once it reaches `api.github.com`.
- **uv index mirrors:** if the org mirrors PyPI, swap `pypi.org`/`files.pythonhosted.org` for the internal mirror host in the allowlist.
- **Not empirically tested here:** this is documentation research, not a built-and-run sandbox. The allowlist should be validated by running one explore with the proxy in log-only mode to catch any host the docs missed, then flipping to enforce.

---

## Sources (all public)

- `mattpocock/sandcastle` — README, `docs/guide/guide-seatbelt.md`, `docs/guide/guide-claude-code.md`, and PR #1682 (`seatbelt()` provider; `network: "none" | "host"`; domain allowlist "left out on purpose").
- Claude Code enterprise network config — `code.claude.com/docs/en/network-config` (authoritative required-hosts table + non-essential-traffic env vars).
- macOS Seatbelt network granularity — Snehan Kekre, "In macOS Seatbelt, bind and listen are two different permissions" (`network-outbound` matches IP+port only, no DNS/SNI).
- Zed PR #59220 — "Enforce the network allowlist via an in-process proxy" (loopback-proxy + Seatbelt-pinned-to-proxy-port pattern).
- Hub spec: `EduardBargues/software-factory-example-home-repo` issue #26 (pilot network posture: outbound for uv/PyPI, Anthropic API, GitHub; allowlist deferred for untrusted issues).
