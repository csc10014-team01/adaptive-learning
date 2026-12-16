# MIRA — Chapter 3 diagrams

Seven diagrams based on the active repository implementation. Labels and captions are in English. The existing overall logical architecture is intentionally not recreated.

## Files and use

- `.drawio`: native editable shapes, text, line icons and connected edges; open in diagrams.net / draw.io.
- `.svg`: vector figure with a white background; preferred for an academic report.
- `.png`: 3600 px wide, white background, 300 dpi metadata. Use the original file, not a screenshot of the preview.
- `previews/`: smaller copies for quick inspection; `overview.html` is a local gallery.
- `build_diagrams.py`: reproducible layout and rendering source; Python standard library + local Chrome/Edge.

Insert each figure at full text width. Keep the long generation, grading and assessment flowcharts on portrait pages. Figure numbering below is a suggested order; replace it with the report's final Chapter 3 numbering.

Pastel boundaries identify functional groups; dashed boundaries identify deployment, optional configuration or a read-only source collection. Navy arrows show control flow or module access as labelled. White cards are components or processing steps, not separate services by default.

## 1. Physical system deployment

[SVG](01_physical_deployment.svg) · [PNG](01_physical_deployment.png) · [Editable draw.io](01_physical_deployment.drawio)

**Caption.** MIRA runs as a browser, a local FastAPI application and a separate Ollama process on one workstation. Source SQLite files are read-only; exam and grading runtime files are writable.

**Code evidence.**

- [src/ui/__main__.py](../../../src/ui/__main__.py)
- [src/ui/routes.py](../../../src/ui/routes.py)
- [src/api/main.py](../../../src/api/main.py)
- [src/grading/config.py](../../../src/grading/config.py)
- [src/grading/qwen_client.py](../../../src/grading/qwen_client.py)
- [src/api/exam_store.py](../../../src/api/exam_store.py)
- [src/grading/store.py](../../../src/grading/store.py)

**Scope and limitations.**

- Loopback addresses describe the default launcher, not an Internet deployment.
- CPU inference is supported; a GPU is optional. The application enforces no RAM/VRAM minimum.
- PCM registry configuration is optional; it does not add a separate database server.

## 2. Backend modules and shared interfaces

[SVG](02_backend_modules.svg) · [PNG](02_backend_modules.png) · [Editable draw.io](02_backend_modules.drawio)

**Caption.** Protected API routes coordinate the modular generator, asynchronous grading worker and configured automatic assessment finalizer. Matching L and D tags identify shared inference and storage interfaces without implying extra services.

**Code evidence.**

- [src/api/main.py](../../../src/api/main.py)
- [src/api/adaptive_generator.py](../../../src/api/adaptive_generator.py)
- [src/exam_generator/orchestration/exam_service.py](../../../src/exam_generator/orchestration/exam_service.py)
- [src/exam_generator/adaptation/planner.py](../../../src/exam_generator/adaptation/planner.py)
- [src/grading/service.py](../../../src/grading/service.py)
- [src/grading/engine.py](../../../src/grading/engine.py)
- [src/grading/rubric_assessment.py](../../../src/grading/rubric_assessment.py)
- [src/grading/assessment_store.py](../../../src/grading/assessment_store.py)
- [src/grading/pcm.py](../../../src/grading/pcm.py)

**Scope and limitations.**

- The backend is one process, not three microservices.
- Automatic assessment requires a compatible configured registry and M3 profiles.
- The legacy explicit-level PCM API remains separate from automatic levels.

## 3. Adaptive exam generation and approval

[SVG](03_exam_generation.svg) · [PNG](03_exam_generation.png) · [Editable draw.io](03_exam_generation.drawio)

**Caption.** The request mode selects adaptive planning or the implemented non-adaptive bank assembler. Adaptive evidence checks are per skill; template mathematics is deterministic and Qwen supplies wording only. Validation, bounded fallback and explicit revision approval precede delivery.

**Code evidence.**

- [src/api/main.py](../../../src/api/main.py)
- [src/api/services.py](../../../src/api/services.py)
- [src/exam_generator/adaptation/policy.py](../../../src/exam_generator/adaptation/policy.py)
- [src/exam_generator/adaptation/planner.py](../../../src/exam_generator/adaptation/planner.py)
- [src/exam_generator/adaptation/difficulty_allocator.py](../../../src/exam_generator/adaptation/difficulty_allocator.py)
- [src/exam_generator/adaptation/source_selector.py](../../../src/exam_generator/adaptation/source_selector.py)
- [src/exam_generator/orchestration/exam_service.py](../../../src/exam_generator/orchestration/exam_service.py)
- [src/exam_generator/orchestration/question_generation.py](../../../src/exam_generator/orchestration/question_generation.py)
- [src/exam_generator/orchestration/review_service.py](../../../src/exam_generator/orchestration/review_service.py)

**Scope and limitations.**

- No global evidence threshold silently switches an adaptive request into a standard exam.
- The default planner uses min_evidence=3 and mastery_target=2.0; both are policy settings.
- Non-adaptive generation currently uses FakeExamGenerator and does not call Qwen.
- Indirect validation does not prove mathematical semantic equivalence.
- Wording attempts, Direct fallback and template exclusion are bounded by a common deadline.

## 4. AI-assisted grading and rubric assessment

[SVG](04_ai_grading.svg) · [PNG](04_ai_grading.png) · [Editable draw.io](04_ai_grading.drawio)

**Caption.** The worker grades each answer against its exact approved snapshot, verifies supported evidence and arithmetic, and separately assesses whole-answer achievement. Question results are durable before overall feedback and configured automatic skill assessment.

**Code evidence.**

- [src/grading/adapter.py](../../../src/grading/adapter.py)
- [src/grading/service.py](../../../src/grading/service.py)
- [src/grading/engine.py](../../../src/grading/engine.py)
- [src/grading/rubric_assessment.py](../../../src/grading/rubric_assessment.py)
- [src/grading/qwen_client.py](../../../src/grading/qwen_client.py)
- [src/grading/store.py](../../../src/grading/store.py)
- [src/grading/routes.py](../../../src/grading/routes.py)

**Scope and limitations.**

- One verdict repair and one rubric-stage repair are separate bounded budgets, each configurable to zero.
- Provider failures/timeouts do not trigger a verdict retry; unresolved outputs remain UNCERTAIN.
- Source quoting and arithmetic checks do not prove unrestricted mathematical reasoning.
- Feedback is deterministic; there is no separate LLM feedback-writing call.
- COMPLETED grading may still have a pending or failed assessment update.

## 5. Prompt construction and model output contracts

[SVG](05_prompt_construction.svg) · [PNG](05_prompt_construction.png) · [Editable draw.io](05_prompt_construction.drawio)

**Caption.** Verdict and whole-answer achievement use different prompt contracts. The verdict model returns actions and a quoted final answer; Python derives the question verdict. A separate rubric prompt returns an ordinal level or null, with reasons and source quotations.

**Code evidence.**

- [src/grading/engine.py:question_data,make_payload,case_schema](../../../src/grading/engine.py)
- [src/grading/rubric_assessment.py:INSTRUCTIONS,Proposal,assess_level](../../../src/grading/rubric_assessment.py)
- [src/grading/rubric.py](../../../src/grading/rubric.py)
- [src/grading/qwen_client.py](../../../src/grading/qwen_client.py)

**Scope and limitations.**

- reference_solution is not a separate field in the frozen verdict prompt; reference reasoning is carried by the question rubric.
- The rubric prompt does include reference_solution and the shared level definitions.
- The exam-quality rubric C1–C4 is never used to grade student work.
- The expected JSON shown is a model proposal, not the final persisted API schema.

## 6. Automatic skill assessment from accumulated evidence

[SVG](06_skill_assessment.svg) · [PNG](06_skill_assessment.png) · [Editable draw.io](06_skill_assessment.drawio)

**Caption.** Compatible configuration enables automatic finalization after grading. Valid question-level observations are accumulated by primary skill, evaluated jointly with PCM/EAP, mapped through mastery cutoffs and committed atomically for subsequent profile and planning requests.

**Code evidence.**

- [src/grading/service.py:submit,finalize,start](../../../src/grading/service.py)
- [src/grading/assessment_store.py:finalize_assessment](../../../src/grading/assessment_store.py)
- [src/grading/pcm.py:Registry,estimate,mastery_level](../../../src/grading/pcm.py)
- [src/grading/store.py:admit,apply_pcm](../../../src/grading/store.py)
- [src/api/main.py:current_profile](../../../src/api/main.py)
- [src/grading/routes.py](../../../src/grading/routes.py)

**Scope and limitations.**

- Automatic assessment requires M3 profiles, rubric-enabled grading and a registry for student-answer-v1.
- A blank answer in supported context is eligible level 0; unresolved/context-unsupported answers are excluded.
- The default generated registry is synthetic, not empirically calibrated.
- The legacy explicit-level API is separate and uses its own pcm_reviews table.
- No late observations are added after an attempt has been finalized; incompatible parameter histories require migration.

## 7. Database responsibilities and data flow

[SVG](07_database_dataflow.svg) · [PNG](07_database_dataflow.png) · [Editable draw.io](07_database_dataflow.drawio)

**Caption.** Read-only source databases are separated from writable exam and grading stores. Exam revisions freeze grading context, while the grading store holds raw submissions, attempt identity, observations and derived skill estimates. Profile lookup composes initial data with runtime results.

**Code evidence.**

- [src/api/data_adapter.py](../../../src/api/data_adapter.py)
- [src/exam_generator/api/m3_adapter.py](../../../src/exam_generator/api/m3_adapter.py)
- [src/exam_generator/api/question_repository.py](../../../src/exam_generator/api/question_repository.py)
- [src/exam_generator/api/template_repository.py](../../../src/exam_generator/api/template_repository.py)
- [src/api/exam_store.py](../../../src/api/exam_store.py)
- [src/grading/adapter.py](../../../src/grading/adapter.py)
- [src/grading/store.py](../../../src/grading/store.py)
- [src/grading/assessment_store.py](../../../src/grading/assessment_store.py)

**Scope and limitations.**

- The boxes represent SQLite files, not separate database server processes.
- Rubrics and references are held inside revision/context JSON, not an invented rubric table.
- SQL updates of the canonical source databases are not implemented in the active application path.
- Legacy manual pcm_reviews records do not replace the automatic observation history.
- Profile composition is a read-time view, not a new physical database.

## Verification

`layout_audit.json` records connector intersections with card interiors. `text_audit.json` records any text extending outside its owning card, measured in Chromium with actual font metrics. All seven PNG exports were visually inspected. These checks verify figure rendering; no application code is changed by the figure builder.

Run from the repository root:

```powershell
.\.venv\Scripts\python.exe docs/diagrams/chapter3/build_diagrams.py
```
