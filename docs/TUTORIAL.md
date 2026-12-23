# RemediGenius on a real account

These captures come from the released v0.9.1 installation running on a live AWS account (Hermes 0.23.1, pinned by
image digest), after a real scan of the account's security services. Account ids, ARNs, role names and bucket
names are redacted to the documentation's example values. They show what RemediGenius produces, not a guarantee
of complete coverage or of model reliability. The current release runs on Hermes 1.0.8, so Hermes's own screens can
look different.

## The attention board

![The v0.9.1 attention board: P1–P4 queue, scoring reasons, and summary counts](media/spot-v091/board-overview.png)

One scan becomes a prioritized queue. Each issue carries a written scoring reason (threat versus posture,
business criticality, toxic combinations) and the observation time. The summary counts and the "no change
since the previous scan" line come from the committed snapshot, not a model guess.

## The whole board, including coverage

![Animated tour of the board scrolling from the priority queue to the coverage matrix](media/spot-v091/board-tour.gif)

The coverage matrix shows what a quiet board can hide: for each account, which sources were read,
partial, denied or not enabled. Absence of findings is not a clean bill of health. The full board is also
available as a [single still](media/spot-v091/board-full.png).

For the exact report, with no model paraphrase, type `/triage coverage` in chat or run
`rgtriage --durable digest --coverage`. It reads the committed snapshot; it doesn't scan AWS.

## Organization knowledge

![The Knowledge tab: reviewed organization concepts that inform priorities](media/spot-v091/knowledge.png)

The Knowledge tab holds what RemediGenius knows about your organization (applications, accounts, teams,
ownership and accepted risks) in Open Knowledge Format. Reviewed concepts change priorities, and the agent
cites them. *Overview → What the desk is missing* lists the gaps that matter: unowned P1/P2 resources,
accounts without a description.

## Drive it in chat

The board is the result; you drive it by asking. Start with the [prompt pack](PROMPTS.md): "What needs my
attention?", "Why is this issue P1? Show the evidence.", "Propose a fix — check for matching IaC first."
Investigation is bounded and read-only. Fixes are proposals you review and apply through your own change process.

## What this doesn't prove

A screenshot isn't live-AWS acceptance evidence for your account, and it isn't a model-reliability guarantee.
Coverage depends on the services, regions and permissions you enable. The release's own fresh-Spot validation
record, including what wasn't tested, is
[VALIDATION.md](https://github.com/RajaRenga/RemediGenius-CE/releases/download/v0.9.4/VALIDATION.md).

---

## A reproducible synthetic demo

For CI and maintainer use, the offline demo pushes clearly synthetic findings through the real pipeline
and writes the same board page a real scan writes. It is not a substitute for testing against your own AWS
account:

```bash
python tools/demo.py --html
```

Open the generated `demo-board.html`. A reproducible coverage fixture and seeder live in
[examples/coverage-demo](../examples/coverage-demo/README.md) for a separate demo installation. The condensed
recording below used synthetic data on Hermes 0.21.7, before this release; it shows the interaction shape,
not v0.9.1 acceptance.

[![Condensed synthetic dashboard recording](media/hermes-triage/hermes-coverage.gif)](media/hermes-triage/hermes-dashboard.mp4)

[Full synthetic recording (MP4)](media/hermes-triage/hermes-dashboard.mp4) ·
[Coverage response still](media/hermes-triage/coverage-response.png)