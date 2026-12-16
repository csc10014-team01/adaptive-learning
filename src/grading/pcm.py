"""PCM estimates for one approved submission, grouped by primary skill."""

from collections import defaultdict
from math import exp, fsum, isclose, log, sqrt
from typing import Annotated, Literal

from pydantic import Field, model_validator

from src.api.data_adapter import ApiFailure
from src.grading.schemas import Contract, ID, Skill, Text
from src.grading.rubric import RUBRIC_VERSION

Threshold = Annotated[float, Field(strict=True, ge=-10, le=10, allow_inf_nan=False)]


class ItemParameters(Contract):
    skill_id: Skill
    thresholds: Annotated[list[Threshold], Field(min_length=1, max_length=32)]
    categories: list[Text]

    @model_validator(mode="after")
    def check_levels(self):
        if len(self.categories) != len(self.thresholds) + 1:
            raise ValueError("Provide a rubric description for every category including zero")
        return self


class Registry(Contract):
    version: ID
    # None denotes the legacy manually supplied categories, not automatic levels.
    rubric_version: ID | None = None
    parameter_status: Literal["synthetic", "calibrated", "unspecified"] = "unspecified"
    # Four ordered theta cuts map to mastery categories 0..4.
    mastery_cuts: Annotated[list[Threshold], Field(min_length=4, max_length=4)]
    items: dict[str, ItemParameters]

    @model_validator(mode="after")
    def check_cuts(self):
        if self.mastery_cuts != sorted(set(self.mastery_cuts)):
            raise ValueError("Mastery cuts must strictly increase")
        if self.rubric_version is not None:
            if self.rubric_version != RUBRIC_VERSION:
                raise ValueError("Unsupported automatic rubric version")
            if any(len(item.categories) != 5 for item in self.items.values()):
                raise ValueError("Automatic rubric requires five categories and four thresholds")
        return self

    def item_for(self, source, primary=None):
        key = f"{source['kind']}:{source['id']}"
        # A template may be allocated to different primary skills. Parameters
        # for one target must never silently stand in for a different target.
        return self.items.get(f"{key}:{primary}") or self.items.get(key)


class Review(Contract):
    parameter_version: ID
    # A teacher-confirmed category, indexed by the approved question instance ID.
    levels: Annotated[dict[ID, Annotated[int, Field(strict=True, ge=0, le=32)]], Field(min_length=1, max_length=10)]


def estimate(observations):
    """Normal(0,1) prior, uniform quadrature from -12 to 12 in 0.05 logits."""
    grid = [i / 20 for i in range(-240, 241)]
    logs = []
    for theta in grid:
        likelihood = -0.5 * theta * theta
        for level, thresholds in observations:
            logits = [0.0]
            for delta in thresholds:
                logits.append(logits[-1] + theta - delta)
            peak = max(logits)
            likelihood += logits[level] - peak - log(sum(exp(x - peak) for x in logits))
        logs.append(likelihood)
    peak = max(logs)
    weights = [exp(x - peak) for x in logs]
    total = fsum(weights)
    mean = fsum(x * w for x, w in zip(grid, weights)) / total
    sd = sqrt(fsum(w * (x - mean) ** 2 for x, w in zip(grid, weights)) / total)
    return mean, sd


def assess(snapshot, review, registry):
    if review.parameter_version != registry.version:
        raise ApiFailure(409, "PCM_VERSION_CONFLICT", "Reload the PCM parameter version.")
    questions = {q["question_id"]: q for q in snapshot["questions"]}

    if review.levels.keys() - questions.keys():
        raise ApiFailure(422, "PCM_UNKNOWN_QUESTION", "Question outside approved revision.")
    groups = defaultdict(list)
    for qid, level in review.levels.items():
        question = questions[qid]
        source = question["source_ref"]
        item = registry.item_for(source, question.get("target_skill_id"))
        if (not item or item.skill_id not in question["skill_ids"]
            or (question.get("target_skill_id") and item.skill_id != question["target_skill_id"])
            or level > len(item.thresholds)):
            raise ApiFailure(422, "PCM_INVALID_OBSERVATION", "Check source parameters, skill and rubric category.")
        groups[item.skill_id].append((level, item.thresholds))
    results = {}
    for skill, observations in groups.items():
        theta, sd = estimate(observations)
        # Quadrature can put a mathematically exact boundary a few ulps below it.
        mastery = mastery_level(theta, registry.mastery_cuts)
        results[skill] = {
            "theta_eap": theta,
            "posterior_sd": sd,
            "evidence_count": len(observations),
            "mastery_score": mastery,
        }
    return results


def mastery_level(theta, cuts):
    """Inclusive cuts with tolerance only for quadrature roundoff."""
    return sum(theta >= cut or isclose(theta, cut, rel_tol=0, abs_tol=1e-14)
               for cut in cuts)
