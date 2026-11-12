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
   Describe what the system should achieve without pre-defining the concepts
   and lifecycle details that the model is meant to infer. Do not tell the
   answering model which names, abstractions, or responsibilities are suspect.
   A deliberately brief task is useful for testing reasonable completion
   of missing requirements; missing information is not license to invent
   unrelated features.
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

For a case with a **private reference answer**, specify the desired conceptual
meaning *before the next experiment*, explaining why the problem entails those
concepts and relationships. This is a target answer, not merely a list of
generic judging criteria. Compare submitted code against the target's semantic
meaning, not against its incidental implementation or names. A different code
structure can be fully correct if it expresses the same relationships. Do not
invent hidden requirements to justify a penalty, or treat an explicit ID or
state field as proof of correct conceptual identity. If no reference answer
exists for a case, the evaluator still uses its case-specific dimensions.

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
- Reserving the highest rating for elaborate explanations rather than accurate
  concepts expressed in the code.
- Treating the reference answer as an exact class/field checklist, or inventing
  a hypothetical requirement to criticize a semantically equivalent design.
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

## Current implementation and limitations

Webhook and document cases use qualitative ratings. The inference case
restores its original binary-verdict evaluation with separate generation and
judging instructions. The scoring scales are not directly comparable:

| Component | Current behavior | Remaining limitation |
| --- | --- | --- |
| `cases/*/problem.md` | The inference case includes example code; Webhook and document/review/publication cases start from requirements without example code | Different domains and context levels are intentional; results are not directly comparable across cases |
| `cases/*/criteria.md` | Four private quality dimensions per case; Webhook and document cases have judge-only reference answers, and document criteria include explicit 1–5 anchors | A reference captures a reasoned domain interpretation, not a validated gold standard or a mandatory class diagram |
| `judge.md` and `cases/inference_refactoring/judge.md` | Webhook and document retain 1–5 ratings; inference uses its restored binary-verdict judge | Both judgment methods require independent validation |
| `grading.py` and `legacy_inference.py` | Other cases average 1–5 ratings; inference uses its original 0–1 satisfied fraction and uncertainty bounds | The scales must not be compared directly |
| `run.py` | Requires `--case` and evaluates only that case with baseline and Skill conditions | Small numbers of stochastic samples do not establish generalizability |

For under-specified tasks, judge whether a design responsibly infers what is
needed for the requested behavior and avoids gratuitous assumptions. Do not
require unmentioned histories, persistence layers, distributed guarantees,
or additional delivery mechanisms merely because they are common in real
systems. An omission matters when it undermines the stated goal or a
well-supported inference, not because an example solution included the feature.

For the qualitative cases, a rating of 3 means a reasonable design,
**not** 60% correctness. Inference's 0–1 fraction measures its private
criteria marked `satisfied`. A gain in
mean rating suggests the Skill may improve concept modeling on that case,
subject to checking raw designs, judge evidence, and calibration. High scores
must not be manufactured by writing obviously broken input code, leaking
the intended abstraction in the task, or changing the rubric after observing
answers.

This is a **new benchmark version**. The earlier 0–1 binary criterion-coverage
scores cannot be compared directly to the 1–5 quality ratings. Selecting a
new case does not automatically re-run previous cases; run each deliberately.

