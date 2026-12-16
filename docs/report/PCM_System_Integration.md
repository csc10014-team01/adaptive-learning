# System design and PCM integration

Chapter 3 contribution · Đoàn Khánh Như · Backend and System Integration

> **Update 2026-12-16:** The sections below document the earlier manual-review,
> latest-assessment implementation. The current automatic path assigns whole-answer
> rubric levels and estimates each skill from accumulated, deduplicated observations.
> See [implementation and API](Automatic_Assessment_Implementation.md) and
> [ADR-005](../decisions/ADR-005-automatic-rubric-cumulative-assessment.md).

## 3.1 Overall system architecture

MIRA serves a teacher interface and a FastAPI backend on the same machine. A rule-based planner reads the student profile and selects skills, difficulty levels and sources for an exam. The generation service assembles questions and can call Qwen through Ollama to phrase template instances. The teacher reviews the questions and their grading criteria. Approval records an immutable revision, so subsequent edits can create a new draft while a submission still refers to the revision the student answered.

```mermaid
flowchart LR
  UI[Teacher UI] --> API[FastAPI]
  API --> GEN[Planner and exam generator]
  GEN --> M3[(Question bank and sample profiles)]
  GEN --> LLM[Local Qwen via Ollama]
  API --> EX[(Exam revisions)]
  API --> GR[Grading service and worker]
  EX --> GR
  GR --> LLM
  GR --> DB[(Runtime grading database)]
  T[Teacher API client] --> PCM[Protected PCM review endpoint]
  REG[Versioned item registry] --> PCM
  PCM --> DB
  DB --> P[Current student profile]
  M3 --> P
  P --> GEN
```

The grading worker saves the raw submission, question context and per-question verdicts in the grading database. With M3 profiles and a configured PCM registry, a teacher can confirm ordered rubric levels through the API. These levels supply the observations for the estimator. The student profile view, plan preview and exam generator all use the same profile lookup.

## 3.2.1 Class diagram

```mermaid
classDiagram
  class ExamResponse {
    exam_id
    revision
    student_id
  }
  class ExamQuestion {
    question_id
    source_ref
    skill_ids
  }
  class GradingContext {
    approved_snapshot
    answers
    exam_revision
  }
  class GradingService {
    submit()
  }
  class GradingStore {
    confirm_pcm()
    apply_pcm()
  }
  class Review {
    parameter_version
    levels
  }
  class Registry {
    version
    mastery_cuts
    items
  }
  class ItemParameters {
    skill_id
    thresholds
    categories
  }
  ExamResponse "1" *-- "*" ExamQuestion
  GradingContext ..> ExamResponse : approved revision
  GradingService ..> GradingContext : processes
  GradingService --> GradingStore
  GradingStore ..> Review : validates and saves
  GradingStore ..> Registry : evaluates observations
  Registry "1" *-- "*" ItemParameters
```

An exam question has an instance ID and a source reference. The teacher submits the level against the instance ID shown in the approved exam. The backend uses the source kind and ID to find the item's rubric categories, primary skill and numerical thresholds in the registry. This lets the saved review identify both the question the student saw and the parameters used to evaluate it.

## 3.2.2 Sequence diagram

```mermaid
sequenceDiagram
  actor T as Teacher
  participant A as FastAPI
  participant E as Exam store
  participant G as Grading service
  participant S as Grading store
  participant P as Planner
  T->>A: Generate exam for student
  A->>P: Plan from current profile
  A->>E: Save exam, then save teacher-approved revision
  T->>A: Submit answers for that revision
  A->>G: Create grading job
  G->>E: Load approved snapshot
  G->>S: Persist submission, progress and verdicts
  T->>A: Confirm rubric levels for completed job
  A->>S: Validate review and estimate each observed skill
  S-->>T: Return saved estimates via API
  T->>A: Request next adaptive plan
  A->>S: Read latest assessment for each skill
  A->>P: Plan using updated profile
```

## Data flow and persistence

| Data | Persisted location | Used by |
|---|---|---|
| Source questions, templates, initial skill mastery | Read-only M3 databases | Planner, generator and profile lookup |
| Exam content, answers, approved rubric and revision | Runtime exam database | Review UI and grading snapshot lookup |
| Submitted answers, snapshot, verdicts and job metadata | Runtime grading database | Grading history and PCM review |
| Confirmed levels, registry snapshot, estimate and posterior SD | One pcm_reviews row per job in the runtime grading database | Profile lookup and repeat requests |

When reopening a profile, the backend starts with the M3 values and overlays matching skills from confirmed assessments. For each skill it uses the most recently submitted assessed job, ordered by job creation time. Other skills retain their existing values. Its evidence count is the number of confirmed items used for that skill in that assessment.

## Integration algorithm and trace

1. Authenticate the teacher and load the completed grading job bound to an approved exam revision.
2. Begin a SQLite write transaction. For a repeat confirmation, return the stored result if the version and levels match. Reject a conflicting confirmation with HTTP 409.
3. Check each supplied instance ID against the saved snapshot. Resolve its source in the registry. Validate the observed level, source skill and parameter version. An invalid item prevents the entire review from being saved.
4. Group the confirmed observations by the registered skill. For each group combine the item likelihoods with a standard normal prior on a grid from −12 to 12 in steps of 0.05. Calculate the posterior mean and standard deviation.
5. Count how many of the four configured mastery boundaries the posterior mean reaches. Store the resulting mastery level, evidence count, parameter and prior versions, review and registry snapshot together.
6. When the next plan is requested, read the resulting profile and apply the existing planner policy.

**Worked integration example.** In the integration test, a teacher confirms category 0 for one binary item with transition threshold 0. Using the test boundaries [−2, −1, 0, 1], the estimator returns θ ≈ −0.41324 and posterior SD ≈ 0.91062. Two boundaries are reached, so mastery is 2/4. The skill has one observation, which the planner classifies as PARTIAL. Retrying the same confirmation after restart keeps the evidence count at one.

**Deployment and validation status.** The PCM endpoint is enabled through PCM_REGISTRY_FILE and accepts reviews on M3 configurations. The worked example uses synthetic thresholds. Classroom use requires versioned item parameters, an agreed rubric for each assessed source, and validated mastery boundaries. Teacher confirmation currently uses the API. In the automated workflow, a confirmed level is supplied explicitly after grading.

Implementation references: [profile and planning routes](../../src/api/main.py), [grading routes](../../src/grading/routes.py), [estimator](../../src/grading/pcm.py), [transactional persistence](../../src/grading/store.py), [integration test](../../tests/integration/test_pcm.py).
