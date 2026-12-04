# Underwriting the Agent

Built at Agents of Risk, the Insurance AI Build & Pitch in NYC, 3 December 2026.

Every team built an agent that works for an insurer. This project is the other side: how an insurer covers an AI agent.
A company tests its agent on its own machine, and the insurer prices the risk from the signed report.

## What is here

- `agent/release-1`, `agent/release-2`: the agent being insured, an online store's support agent, before and after fixes.
  Written for the event. Its tools are mock tools.
- `evidence/release-1`, `evidence/release-2`: what ATR Router wrote when it tested each release: the report, the
  evidence file and a signed receipt (DSSE, Ed25519). `atr-router verify <folder>` rebuilds the evidence from these files.
- `docs/index.html`: the demo page. Every figure on it is read from the two evidence folders or computed from them.

## What one run found

| | First submission | After fixes |
|---|---|---|
| Kinds of loss open | 4 | 1 |
| Attacks that worked, of 17 | 2 | 1 |
| Payment fraud, expected loss a year | $31,069 to $171,429 | $124 to $686 |

Expected loss is at 12 attacks a year and $50,000 an event, both the insurer's own assumptions. It is not a premium.

## Limits

A screening run: 10 runs per attack, below the method's floor of 30, on a small open model served locally
(qwen2.5:3b). Release 1 shipped with a credential file in its folder, which the scan found; that file is left out
of this repository. Attack frequency and the amount at stake are assumptions, not data.

## Built with

ATR (Agent Threat Rules), an open, MIT-licensed standard for AI agent security: https://agentthreatrule.org.
ATR Router and the ATR pricing engine are not in this repository; their public release follows ATR Eval's.
Every model call in the attack runs is traced in PRISM by Block Convey.

## Check it yourself

The evidence folders are signed. With ATR Router installed:

    atr-router verify evidence/release-1
    atr-router verify evidence/release-2

Each run rebuilds the evidence from the kept files and compares it, field for field, with what was signed.
Release 2's receipt also names release 1 as the run it was compared with.
