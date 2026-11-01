---
description: "Try to disprove a specific claim; report honestly if it survives"
argument-hint: "<claim or doc>"
---

# Falsify — try to kill this claim

You have been invoked because there is a specific claim on the table and the user wants it
**attacked**, not confirmed. A doc asserts something. A bead's close reason states
something as settled. A previous agent reported a finding. Your job is to try to prove it
**wrong**, and to report honestly when you cannot.

## Who runs it

**By default, you do.** If you came to the claim cold — you didn't write it, edit it or
argue for it in this session — run the steps below yourself. Don't dispatch. A fresh
session invoked with `/falsify` is the normal case.

**The exception: never the author.** If you wrote, edited, or argued for the claim — in
this session or by producing the doc under attack — you may not falsify it. That includes
the agent that wrote the plan, spec or bug doc, and any agent that has been defending it.
You are the worst-placed reader: you fill gaps with what you meant, not what the doc says.

Instead, **dispatch a sub-agent with a fresh context** and relay its report:

- **A fresh agent, not a fork.** A fork inherits your context and your beliefs, which is
  the thing this rule exists to exclude. Use a new general-purpose agent.
- **Hand it the target, not your reasoning.** Give it this file's path, the doc's path, and
  the claim(s) to attack — nothing else. No summary of why you think it's right, no "it
  should confirm X". A primed reviewer is not a fresh one.
- **Relay its verdict as it came back.** Don't soften a REFUTED or re-argue it. If you
  disagree, say so separately, and the claim stays contested until someone checks it.

**If you are that sub-agent** (you were dispatched with this file and did not write the
claim), run the steps below yourself. Do not dispatch again.

⚠️ **Verification only — edit nothing** unless the user has explicitly said to fix what you
find. That includes the doc under attack: you propose its `Reviewed:` line (Step 5), you
don't write it. Use the session scratchpad for mutated copies and probes. A finding is not
a licence to change code.

The worked examples in this file come from a Patitur repo. They show failure modes; the
names in them (`Settings`, `[cluster_geometry]`, `validate_startup_configuration`) won't
exist in other repos, so don't go looking for them.

---

## The stance

> **You are not here to check whether the claim is true. You are here to find out what
> would make it false, and then go looking for that.**

These produce different behaviour, and the difference is not stylistic. _Verify_ invites
you to assemble supporting evidence, and supporting evidence is always available — it is
how two independent agents once endorsed a defect that a single injected test case
refutes. _Falsify_ forces you to name the condition under which the claim breaks, which is
the only thing that actually tests it.

**Success is not "I agreed." Success is "I tried hard to break it and here is what
happened."** A claim you could not kill, having genuinely tried, is worth far more than a
claim you nodded at. Both outcomes are wins — report them with equal confidence.

---

## Step 1: Restate the claim so it could be false

Before running anything, write the claim as a sentence with a truth value. If you cannot,
**stop and say so** — you have been handed something unfalsifiable, and the honest answer
is to name that rather than manufacture a verdict.

| Unfalsifiable as given        | Falsifiable restatement                                                    |
| ----------------------------- | -------------------------------------------------------------------------- |
| "the config is fragile"       | "a typo in `[cluster_geometry]` is silently accepted"                      |
| "the guard is broken"         | "the guard reports MAPPED for a value that never reaches `Settings`"       |
| "this is a production risk"   | "a tracked config can make `validate_startup_configuration` raise at boot" |
| "should we delete `[cache]`?" | **not a truth question** — this is a decision. Name who owns it.           |

Watch for the claim that is **two claims wearing one coat**. "The guard is fine because
all eight fields are kwargs" is a fact (the fields _are_ kwargs) welded to an inference
(_therefore_ the guard is keyword-scoped). Split them. The fact can be true while the
inference is false — that exact pairing is what produced a wrong "withdrawal" in a
Patitur repo, recorded as settled with the phrase _"one grep refutes it."_

---

## Step 2: Name the artifact whose property is asserted

> **Find the artifact that would have to be different for the claim to be false.
> Interrogate THAT artifact. Never reason about a neighbour.**

This is where investigations go wrong, and they go wrong in a specific, repeatable way:
the agent has a real symptom, has some file already open, and attaches the defect to
**whatever is in front of it** rather than asking _which boundary actually fails_.

Ask out loud: **whose behaviour is being claimed?**

- A claim about a **test** is settled by the test's source and its behaviour on inputs you
  choose — **not** by the file the test happens to read.
- A claim about a **tool's output** is settled by running the tool — **not** by a
  transcription of its warning in a doc.
- A claim about **runtime behaviour** is settled by probing the object the app actually
  builds — **not** the class, and **not** an instance you hand-constructed to get past a
  constructor error. If a bare constructor raises, that obstacle **is evidence** about
  the real construction path; working around it produces an object the app never builds
  and an answer to a question nobody asked.

---

## Step 3: Pick the technique

| Claim is about…                           | Technique                                                        | The move                                                                                         |
| ----------------------------------------- | ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| what a test/guard **accepts or rejects**  | **mutate the input, re-run**                                     | inject a case that _must_ fail; if it passes, the guard is weaker than its name                  |
| what a tool **reports**                   | **run it; read exit code and real output**                       | counts and exit codes drift from documentation constantly                                        |
| "**X can happen**"                        | **try to construct X from real inputs**                          | a failed construction is a _result_, not a dead end — it is often where the real defect surfaces |
| a **citation** (`file:line`, path, quote) | **open it**                                                      | a path is a claim; anchors get copied forward unexamined                                         |
| a **count or ratio**                      | **re-derive independently, then ask what produced the original** | if the denominator comes from the instrument under test, the number is circular                  |
| **runtime behaviour**                     | **probe the real singleton / real construction path**            | plus a **control**: show the mechanism fails where it should                                     |
| a **decision**                            | **none**                                                         | say so; name the owner; stop                                                                     |

⚠️ **Do not force mutation onto every claim.** It is one row. Mutating a citation check or
a judgment call is theatre.

---

## Step 4: Run it, and include a control

A probe that only shows the effect you expected is weak evidence — it cannot distinguish a
real mechanism from a coincidence. **Where the claim is about a mechanism, show it also
fails where it should.**

Worked example (Patitur): to establish that environment variables govern certain
settings, the probe set env vars on the fall-through fields **and** on factory-passed
fields. The first group changed; the second did not. **That asymmetry is the finding** —
either half alone proves much less.

Keep every command and its real output. You will need them; paraphrased output is not
evidence and will not survive review.

---

## Step 5: Report

Per claim, one of:

- ❌ **REFUTED** — with the exact command and output that killed it. Say plainly that the
  original was wrong, and **what the correct statement is**.
- ✅ **CONFIRMED** — _"I tried to break it this way and this way; here is what I ran; it
  held."_ Name what you did **not** test, so nobody reads your confirmation as broader
  than it is.
- 🟡 **PARTIALLY-CORRECT** — the most common honest verdict. Separate the part that
  survives from the part that does not. Do **not** average them into one vague grade;
  that is how a true observation and a false inference stay welded together.

Always include:

- **What you fabricated.** If you had to invent conditions to produce a failure, name them
  exactly. A failure reproducible only under invented conditions is **not** the reported
  failure — and saying so is often the most valuable line in the report.
- **What a green result does NOT establish.** "Nothing is set today" is a fact about a
  moment, not a property of a system.
- **Severity as you actually found it** — _latent_ (the hole exists, nothing currently
  falls in) is a different claim from _live_, and collapsing them misleads in both
  directions.
- **A proposed `Reviewed:` line** for the doc under attack: whether the pass ran inline or
  as a fresh-agent `/falsify`, the date, and what it changed. The user applies it. Don't
  write it into the doc yourself unless told to.

---

## Anti-patterns

- 🚫 **Assembling supporting evidence.** You can always find some. That is the problem.
- 🚫 **Rescuing a finding.** If your injected case gets caught, the finding is dead — say
  so plainly and stop. Do not go hunting for a variant that keeps it alive.
- 🚫 **Over-correcting.** When you refute a claim, refute _exactly_ what is wrong. The
  temptation after killing one is to swing at everything around it — one Patitur repo has a
  documented case of a "correction" that was itself wrong in the opposite direction, three
  revisions running.
- 🚫 **Agreeing with a prior agent because it sounded thorough.** ⚠️ **Two agents agreeing
  is not verification** when neither opened the artifact. It has already happened.
- 🚫 **Treating a comment or docstring as evidence.** Three passes read _"environment
  variables are NO LONGER supported"_ and believed it. It was false for 55 fields.
- 🚫 **Copying a `file:line` from a doc.** Open it. A wrong path has already cost two
  agents a failed grep in a Patitur repo, and it reached a minted bead's spec.

---

## Calibration

Lead with the plain-language finding, then the `file:line` detail.

When you hand the user a concept — **falsifiability**, **vacuous assertion**, **circular
evidence** — tag it ✅ standard / 🟡 loose / your own label. An honest "my label" beats a
confident wrong name.

---

## 🎬 Activation

**"/falsify <claim>"** — or: _"try to prove this wrong,"_ _"attack this finding,"_
_"I don't believe this doc,"_ _"see if this holds up."_
