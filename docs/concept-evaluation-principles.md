# Concept-modeling evaluation principles

This document defines the **evaluation goal**, criteria for useful problems,
and how to judge solutions. Apply these principles before adding or revising a
benchmark. They take precedence over optimizing the score reported by any
particular E2E run.

## What the benchmark is intended to measure

The target is **the quality of conceptual modeling under ambiguity**: whether a
model can recognize the appropriate conceptual boundaries, identities,
lifecycles, responsibilities, and relationships in a domain, then express them
in an economical, coherent design.

This is **not** a test of detecting an obvious bug, satisfying a list of
requirements, remembering conventional class names, or reproducing the author's
favorite architecture. A problem is useful precisely when several
implementations can be technically reasonable while their conceptual precision
differs.

A high score should mean *a better justified, more precise and economical
conceptual design*, **not** that the answer matches one canonical set of names
or passes more binary defect checks.

Correctness and conceptual quality are different axes:

- A functionally correct design may have an imprecise conceptual boundary.
- A minor incidental coding mistake does not necessarily invalidate a strong
  conceptual model. Record functional errors separately and distinguish errors
  that compromise the proposed design itself.
- A blatant functional defect may be worth detecting in another benchmark, but
  it must not serve as the main "gold" signal for this one.

## Designing a discriminating problem

1. **Use a credible domain and a plausible starting point.** Prefer domain
   concepts whose correct boundaries require understanding actual processes
   and lifecycles. Familiar CRUD data models, mechanically inconsistent state,
   intentionally broken invariants, and obviously nonsensical domain entities
   tend to measure generic bug detection, not conceptual discernment.
2. **Make the distinction subtle, not artificial.** Starting from an
   antipattern is allowed. What matters is whether an otherwise reasonable
   engineer could plausibly have produced it. The problem should remain
   coherent without making a class carry obviously unrelated identities or
   introducing a deliberately impossible operation.
3. **Preserve enough context to reason, but do not provide the answer.**
   Describe what the system does, key processes, and relevant lifecycle
   facts. Do not tell the answering model which names, abstractions, or
   responsibilities are suspect. Avoid gratuitous statements that reveal
   the hidden rubric, such as declaring that an `API` abstraction cannot use
   an external LLM.
4. **Ask for a fresh design when testing modeling rather than critique.**
   A request to "find abstraction errors" induces forced criticisms, while
   "refactor if necessary" induces conservative local edits. For the current
   case, ask how the model would design and implement the mechanism from
   scratch, show the main Python code, and explain its choices, ignoring
   migration cost, compatibility, and incidental constraints. The same
   behavior and requirements still need to be supported.
5. **Allow genuine alternatives.** A per-invocation orchestration object,
   a function, or another arrangement can all be valid if their identities,
   scopes, and responsibilities are coherent. Do not insert a contrived
   requirement merely to eliminate an alternative that is otherwise sound.
6. **Validate one case before scaling out.** A proposed benchmark is not
   proven discriminating by its author's intuition. Inspect baseline and
   Skill-assisted answers, their actual designs, and judge evidence. Do not
   make the task easier or plant obvious bugs solely to manufacture a gap.
   Keep the problem stable while validating its discrimination.

### Running example: a decorated inference function

In the current case, each `@infer` invocation has an execution lifecycle, a
collaborator obtains the next step's inference action, and an inference may
contain multiple such steps and tool executions.

Names such as `InferenceManager`, `InferenceAPICall`, and `InferenceRun`
can plausibly appear in real code. They are **not inherently invalid**.
They are deliberately interesting because the code's *actual scope* may be
better represented by concepts such as one invocation, a choice-making
strategy, or a step-level decision. The names of those alternatives are
illustrative, **not required answers**.

A judge should ask what each proposed class or function **is**, how long it
lives, what it controls, and whether those choices fit the described
mechanism. For instance, an interface named `InferenceAPICall` is not
automatically tied to HTTP merely because it contains `API`, and a class
named `InferenceManager` is not automatically incorrect merely because it
exists once per invocation. Stronger designs make the represented concepts
more precise; weaker yet plausible designs can still receive partial credit.

## How answers should be evaluated

Evaluate the **resulting design, especially its proposed code**; use prose to
interpret the code, but do not substitute a well-worded critique for a design
that was not implemented in the answer.

Assess these dimensions qualitatively and with evidence:

- **Concept precision:** Does each concept capture a coherent domain meaning,
  identity, scope, and lifecycle? Are names faithful to those meanings?
- **Boundaries and integration:** Are responsibilities separated when their
  behavior and identity require it, and combined when splitting would
  introduce artificial concepts?
- **Relations and consistency:** Do interfaces, types, histories, and
  orchestration reflect how the concepts actually interact across the
  required processes?
- **Necessity and economy:** Are the concepts sufficient for the required
  behavior without needless abstractions or accidental coupling?

**Grade degrees of quality, not just the presence or absence of an expected
fix.** A defensible design can be merely adequate; a more precise design can
be better; an elegant but needlessly complicated design can be worse.
Evaluate the *distance in quality*, supported by concrete consequences of the
design decisions.

A useful future judging approach is a **calibrated ordinal quality rating**
for each dimension (for example 1–5, with explicit anchors for poor,
plausible-but-imprecise, and compellingly precise), plus written evidence
from the code and a holistic consistency check. No single numeric scale is
mandatory, but the evaluator must be able to express **partial merit and
meaningful improvement**. If the evidence does not support a distinction,
acknowledge that uncertainty rather than inventing a decisive penalty.

Prefer explaining a comparative difference between two plausible solutions
over declaring one "incorrect" because a preferred identifier did not appear.
Maintain blind condition labels; use side-by-side, condition-blind comparison
for calibration where helpful, and consider possible ordering bias.

### Anti-patterns in judging

- Treating `InferenceManager` or `InferenceAPICall` as a functional error
  simply because their names are less expressive than alternatives.
- Marking an otherwise plausible design as "contradicted" merely for using
  terminology different from the exemplar.
- Giving full credit for a list of good rename suggestions that is not
  reflected in the submitted design.
- Equating code compilation, flow completeness, or absence of obvious bugs
  with conceptual excellence.
- Giving every coherent implementation full credit on an overly broad
  "overall quality" criterion.
- Counting criteria met as if a 50% score meant the design's quality was 50%.
- Overweighting the author's preferred class layout or adding an arbitrary
  class-count requirement.

## Experimental discipline

- Freeze the scenario, evaluation instructions, and scoring rules **before**
  reviewing the run's outcomes. Do not retroactively reinterpret or rewrite
  criteria to make the Skill appear better.
- Keep generation prompts, model, reasoning setting, iteration count, and
  other conditions the same across baseline and Skill-assisted runs. Only
  Skill guidance should differ. Do not leak private criteria to the model.
- Keep the general-purpose Skill unchanged while diagnosing a particular
  case. A benchmark-specific patch to the Skill is not evidence of broad
  conceptual improvement.
- Run multiple independent generations; analyze raw outputs, rationale,
  judge evidence, and variance. A small average score delta alone is
  insufficient. Check whether the evaluator can distinguish both strong and
  weak *plausible* designs, and audit surprising decisions manually.
- If the problem, prompt format, rubric, scoring scale, or judge instructions
  change, **version the benchmark**. Scores from different versions are not
  directly comparable.
- If answers exhibit no meaningful differences, consider whether the
  task, model, or rubric has enough discriminatory power. Do not manufacture
  obvious defects to force a result.
- Record deviations and unresolved ambiguities honestly; an inconclusive
  outcome is valid evidence.

## Current implementation versus intended methodology

The existing `evals/concept_modeling` harness does **not yet fully implement**
the qualitative evaluation described above:

| Component | Current behavior | Gap against the target |
| --- | --- | --- |
| `cases/inference_refactoring/problem.md` | Requests a new Python design and its rationale | Aligned with the current problem-setting goal |
| `cases/inference_refactoring/criteria.md` | Four case-specific expected judgments (M01, A01, R01, C01) | Can reward reproducing a preferred interpretation of the three original concepts, rather than comparing degrees of conceptual precision |
| `judge.md` | Assigns `satisfied`, `missing`, `contradicted`, or `uncertain` to each criterion | Cannot express that two plausible choices differ in quality without treating one as missing or contradictory |
| `grading.py` | Counts satisfied criteria, producing a fraction of four (or an uncertainty interval) | This is **criterion coverage**, not a calibrated measurement of the design's overall conceptual quality |
| C01 criterion | Checks for coherent Python flow and avoidance of gratuitous complexity | Useful supporting check, but too broad and mostly functional to measure fine-grained conceptual quality |

The existing score should therefore be labeled and interpreted as
**criterion coverage** until grading and judge instructions are revised and
calibrated. This document states the intended methodology; it does **not**
silently change the benchmark's scoring behavior or validate prior scores.

Before claiming a qualitative Skill advantage, calibrate the evaluator on
multiple plausible alternatives (including alternatives that preserve the
original names for good reasons), inspect the judgments, and update the
scoring method in a separately reviewed change.
