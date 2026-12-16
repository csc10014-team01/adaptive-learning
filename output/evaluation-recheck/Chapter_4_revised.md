## 4.2 Evaluation Objectives and Metrics

The evaluation covers exam generation (EG), AI-assisted grading (AG), skill assessment (SA), functional testing (FT), and performance (PF). It separates content quality from software correctness: passing a test suite does not establish that AI judgments are accurate.

Two rubrics serve different purposes. Exam quality uses C1 mathematical correctness (35 points), C2 pedagogical and skill alignment (25), C3 language and structure (20), and C4 personalization (20). Criterion ratings range from 0 to 4 and are converted to their allocated points. Genuinely inapplicable criteria are excluded and the remaining score is normalized to 100; missing ratings remain incomplete. An exam must reach 80/100 without a hard-fail.

The student-answer rubric, `student-answer-v1`, supplies ordered observations for PCM:

| Level | Demonstrated work |
|---|---|
| 0 | Blank answer or no relevant correct work. |
| 1 | Relevant recognition or setup, without a suitable solution method. |
| 2 | A suitable approach, with an essential omission or substantial error. |
| 3 | Valid main reasoning, with a local arithmetic error or minor omission. |
| 4 | Correct, sufficiently justified work, including valid alternative methods. |

The level is assessed from the whole answer, separately from the verdict and first-error feedback. An INCORRECT verdict may still receive levels 1–3. The level is not a point total or the final skill mastery level. Unresolved judgments and technical failures receive no observation rather than level 0. Teacher inspection is optional during use; evaluation still requires reference labels prepared independently of the model.

Table 4.2. Evaluation metrics and project acceptance targets

| ID | Measurement | Target |
|---|---|---|
| EG01 | Complete saved exams / valid generation requests attempted; failures and timeouts count as unsuccessful. | ≥95% |
| EG02 | Exam score under C1–C4, with all applicable criteria rated and hard-fails recorded. | ≥80/100; no hard-fail |
| EG03 | Completed exams satisfying every applicable planning rule / exams checked. | 100% |
| AG01 | Verdicts matching reference labels / labelled answers attempted; processing failures are non-matches. | ≥90% |
| AG02 | Correct first-error location and explanation / attempted answers with an identifiable reference error. | ≥90% |
| AG03 | Exact rubric-level matches / attempted answers with reference levels; null outputs and failures are non-matches. | ≥80% |
| AG04 | Answers assigned a valid level eligible for PCM / attempted answers with reference levels. | ≥90% |
| SA01 | Cases with the expected cumulative, deduplicated evidence count / cases checked. | 100% |
| SA02 | Largest absolute EAP difference from an independent calculation using the same inputs and prior. | ≤0.001 |
| SA03 | Correct mastery mappings / cases checked, including boundaries and absent evidence. | 100% |
| FT01 | Fully passed acceptance tests / attempted tests; Partial does not count as Pass. | ≥95%; all critical tests pass |
| FT02 | Requirements with every planned check fully executed / evaluated requirements. | 100% |
| PF01 | Mean request-to-response time for successful, warm, single-user 10-question generation, including retries, validation and saving. | ≤60 s |
| PF02 | Longest complete profile-retrieval time among successful requests. | ≤2 s |

AG03 and AG04 were added for the automatic rubric stage. Their thresholds are project targets, not validated educational standards. Agreement and coverage are reported together so that abstaining on difficult answers cannot inflate the result.

## 4.3 Experimental Setup

Earlier generation tests used Qwen3-1.7B on 14 November and Qwen3-4B on 20 November and 4 December. The 1.7B batch contained 30 ten-question exams. The 4B review covered 30 four-question exams from 20 synthetic profiles, scored by one reviewer. Grading used the same 18 answers to three questions on 3 and 4 December. The reference verdicts were provisional and had no teacher confirmation.

The recorded 4B environment was Windows 10 Pro, an Intel Core i7-10710U, 16 GB RAM and CPU inference. Grading used temperature 0, seed 42, an 8192-token context, a 120-second timeout per call and at most one repair. The batches differed in model, workload and recorded conditions, so they are not treated as a controlled comparison.

The revised pipeline was checked on 16 December using Windows 11, Python 3.14.6 and isolated SQLite databases; CPU and RAM specifications were not recorded for this recheck. It used rubric version `student-answer-v1` and synthetic PCM parameters. Tests covered 25 numerical input sets containing 85 response observations, 12 evidence-count scenarios, 13 mastery checks, and 30 sequential profile requests over localhost HTTP after one warm-up request. Model responses in the integration checks were scripted; no new live-model accuracy result is claimed.

## 4.4 Evaluation Procedures

For generation, the reviewer solved the questions and checked the displayed answers, solutions, skill alignment and difficulty before scoring C1–C4. For grading, recorded verdicts were compared with the prepared labels and between the two runs. No reference levels were available for evaluating the new automatic rubric stage.

For skill assessment, expected evidence counts were specified before executing attempts, retries, regrading, exclusions and restart scenarios. EAP and posterior SD were compared with a separate direct-likelihood implementation using Simpson integration at step 0.01; the system uses log-likelihood quadrature at step 0.05. Both used a standard normal prior over [-12, 12]. Mastery was checked below, at and above each of four cutoffs, plus a no-evidence case. Profile timing covered the complete HTTP response from a local backend with stored runtime assessments. Inputs, outputs and timings were retained for recalculation.

## 4.5 Evaluation Results

### 4.5.1 Exam Generation

EG01 reached 30/30 complete exams (100%) in the earlier **1.7B** batch. Strict and Experimental modes each completed 15/15; Experimental required 60 model calls versus 42. This establishes completion for that batch, not 4B quality or the reliability of the revised build.

In the 4B review, C1 reached 94.0% of its available rubric points and C3 reached 97.5%. Personalization by skill, C4.1, was lower at 79.1%. These are rubric scores, not percentages of mathematically correct questions. EG02 remains uncalculated because C2.2 was checked for only 21 of 30 exams. C4.3 may be marked N/A where learning history is genuinely absent, but this does not resolve the missing C2.2 ratings.

The earlier fake-generator check followed the difficulty plan in 20/20 cases, leaving EG03 only partly verified. Ten replacement questions were correct and differed from their originals. Indirect wording remained problematic: of two inspected EA0004 Indirect questions, one changed meaning and one was unclear; five subsequent Direct versions were correct. Fresh live checks are needed before claiming this issue is resolved.

### 4.5.2 AI-assisted Grading

AG01 was 13/18 (72.2%) in each earlier 4B run, below the 90% target against provisional labels. Each run returned six UNCERTAIN verdicts. Cross-run consistency was 16/18 (88.9%), and two of three alternative-method answers were accepted in each run. The repeated runs contain the same 18 answers, not 36 independent examples.

AG02 has no complete measured rate. For QA0064, the system identified a method error although the first error was the calculation of 600−216. A correct QA0038 answer also timed out. These cases show why verdict agreement alone is insufficient to evaluate feedback. AG03 and AG04 remain not evaluated: the revised code has passed integration checks, but it still needs a live-model dataset with independently reviewed rubric levels.

### 4.5.3 Skill Assessment

The revised assessment passed all checks in the controlled test sets:

| Metric | Result | Outcome |
|---|---|---|
| SA01 | Correct cumulative evidence counts in 12/12 scenarios. | Pass |
| SA02 | 25/25 input sets within tolerance; maximum EAP difference 2.22×10⁻¹⁶. | Pass |
| SA03 | 13/13 boundary and no-evidence checks correct. | Pass |

The evidence scenarios covered repeated requests, regrading the same attempt, a genuinely new attempt with identical answers, timeout exclusions, profile reads and restart. The final audit retained seven eligible observations across two skills; EAP estimates from this accumulated history also matched the independent calculation. Posterior SD differences were below 10⁻¹².

These results verify aggregation, numerical implementation and mastery mapping under the tested settings. They do not establish that the synthetic item thresholds or mastery cutoffs represent real student ability, or that posterior SD is statistically calibrated.

### 4.5.4 Functional Testing

The current repository suite completed with **1009 passed, 0 failed and 0 skipped**, with 14 additional passing subtests. Coverage included default grading-context preparation, level validation, duplicate prevention, rollback, recovery after restart, profile–planner integration and UI event handling. Model-dependent paths used scripted or recorded responses; UI checks used a simulated DOM and HTTP responses.

The earlier 47-case W07 acceptance record remains separate: 24 Pass, 11 Partial, one Fail and 11 Not run. This gives FT01 = 24/36 = 66.7% for that record and FT02 = 0/8 fully checked requirements. The passing regression suite does not automatically complete its missing manual and live-model checks. Those acceptance records need updating before claiming that the revised build satisfies FT01 and FT02.

### 4.5.5 Performance

PF02 met its target in the new local HTTP check: all 30 requests succeeded, with a maximum of **0.0362 s** and a mean of 0.0175 s. Requests were sequential, used one backend process and included retrieval of stored assessments. This is a small single-user test, not a load or scalability result.

PF01 remains not evaluated under the required warm, ten-question protocol. The earlier four-question timings and the 500-request PCM function benchmark do not measure it. The revised grading path also adds a model call for rubric assessment, so earlier grading times should not be presented as its current latency.

## 4.6 Overall Evaluation and Limitations

The revised pipeline now has direct evidence for cumulative counting, EAP computation, mastery mapping and local profile retrieval. The earlier generation-completion target was met by the 1.7B batch, while 4B verdict agreement remained below target. Complete exam-quality scoring, first-error agreement, automatic rubric accuracy and coverage, current acceptance verification, and ten-question generation timing remain incomplete.

The main limitations are small review samples, one exam reviewer, provisional grading labels and uncalibrated PCM parameters. Unsupported references or unresolved judgments are excluded from assessment updates, and accumulated observations currently receive equal weight without modelling changes in ability over time. No classroom study or comparable baseline establishes learning gains. The evidence therefore supports prototype functionality and tested numerical correctness, with further live-model evaluation needed for reliable grading claims.
