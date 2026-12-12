# RemediGenius

**Your AWS security findings, triaged and ready to fix, without giving an agent write access to anything.**

Every AWS account collects security findings faster than anyone reads them. Security Hub, GuardDuty and
Inspector keep reporting and the queue grows. Deciding what matters and proving it is real takes time
nobody has, and a wrong fix can break production.

RemediGenius does the triage. It runs on Hermes, reads what your AWS services already report through a
read-only role, and gives you:

- A ranked attention board at the start of every session that says what to look at first, in plain language.
- Findings re-checked with read-only AWS calls before you see them, so the report reflects what is true in
  your account now.
- Fixes as Terraform proposals, run through `terraform validate`, tflint and cfn-lint on a scratch copy.
  You review and apply them yourself.
- A local, redacted record of every question and answer, so you can show what was checked and decided.

Built for the platform lead who owns the security queue, and for the founder or CTO keeping an account
clean without a dedicated security team.

![How RemediGenius fits your setup: Hermes as the board you own, RemediGenius as one piece, your AWS, GitHub and channels as the pieces you connect](https://raw.githubusercontent.com/RajaRenga/RemediGenius-CE/main/docs/media/puzzle-board.png)

## Get started

```
hermes plugins install remedigenius
```

Needs Hermes 0.23.1+ and AWS credentials configured for read-only access (the documented setup). Then ask
`/triage`. Installing the plugin adds triage to your existing Hermes; for the dashboard and the one-apply
AWS deployment, follow the [repository README](https://github.com/RajaRenga/RemediGenius-CE#readme).

![Hermes dashboard showing a coverage answer with a per-source table](https://raw.githubusercontent.com/RajaRenga/RemediGenius-CE/main/docs/media/hermes-triage/coverage-response.png)

Real capture of a synthetic demo run, labelled in the image. Asked whether zero findings means safe,
RemediGenius answers with per-source coverage and states that absence is unknown, not clean. The answer
names the sources it could not read alongside the ones it could.

## How it stays safe

- The engine reads AWS through the credentials you configure, a read-only role in the documented setup,
  and never writes to AWS.
- Agent file writes are blocked everywhere except the proposals folder, so your repositories are never
  edited directly.
- `validate` and the pre-publish check run only after your approval, on a scratch copy:
  `terraform init/validate/fmt`, tflint and cfn-lint, never plan or apply. The approval prompt names the
  module and the providers init may install, only ones already in the module's lock file or an
  operator-vetted plugin dir. Proposals cannot add or change `terraform {}` / `required_providers` blocks
  or the lock file.
- Credential stores (`~/.aws`, `~/.ssh`, keys, `.env`, Terraform state) and whole-home or drive-root
  searches are blocked from the agent.
- Replies are held, rendered from evidence and redacted before you see them (`hold_stream`).
- Local traces are on by default: every turn, messages and tool results, redacted, written under your
  Hermes home and kept 30 days. `RGTRIAGE_TRACES=off` disables it. The plugin sends nothing anywhere.
- Findings and chat go to the model provider you configure. The plugin holds no AWS or model credentials,
  makes no network calls of its own, and has no telemetry or self-update.

## What it registers

- Tools: `rg_triage` (scan, list, show, card, rate, doctor, onboarding, knowledge; all read-only) and
  `rg_analytics` (read the redacted traces).
- Slash commands `/triage` and `/rate`; a board summary before the first model call; trace redaction and
  answer formatting hooks.
- Runs `python -m rgtriage` as a subprocess, or talks to a running installation over a local socket. State
  lives in a per-profile home under your Hermes home, so two profiles never share one installation;
  existing `~/.rgtriage` state is kept until you move it.
- Optional overrides, none required: `RGTRIAGE_PYTHON`, `RGTRIAGE_SRC`, `RGTRIAGE_HOME`, `RGTRIAGE_SOCKET`,
  `RGTRIAGE_PROPOSALS`, `RGTRIAGE_STALE_HOURS`, `RGTRIAGE_TRACES`, `RGTRIAGE_TRACES_DIR`,
  `RGTRIAGE_TF_PLUGIN_DIR`.

## Limits

No detectors of its own: it works with what Security Hub, GuardDuty, Inspector and your other AWS services
already report. AWS only, and early software. See
[docs/LIMITS.md](https://github.com/RajaRenga/RemediGenius-CE/blob/main/docs/LIMITS.md).

Apache-2.0.