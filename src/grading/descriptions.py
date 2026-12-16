"""Conservatively detect and rewrite English descriptions shown to students."""

import json
import re


FALLBACK_DESCRIPTION = "Chưa có mô tả tiếng Việt cho bước này."
FALLBACK_RATIONALE = "Chưa có nhận xét tiếng Việt cho câu này."

_ENGLISH_CONTENT_WORDS = {
    "student", "students", "claims", "claim", "says", "said", "uses", "use",
    "chooses", "choose", "choice", "choices", "male", "female", "boys", "girls",
    "multiplies", "multiply", "multiplying", "adds", "subtracts", "divides",
    "gets", "get", "finds", "find", "counts", "count", "number", "numbers",
    "answer", "answers", "because", "therefore", "then", "each", "total",
    "calculate", "calculates", "result", "results", "applies", "apply", "selects",
    "select", "combines", "combine", "assumes", "assume", "sets", "set",
    "first", "next", "last", "wrong", "correct", "condition", "conditions",
    "method", "ways", "way", "arrangements", "arrange", "order", "orders",
    "letters", "digits", "items", "groups", "group", "students", "remaining",
}


def clearly_english(text):
    """Return true only when several distinctive English words are present."""
    if not isinstance(text, str):
        return False
    words = set(re.findall(r"[A-Za-z]+", text.lower()))
    return len(words & _ENGLISH_CONTENT_WORDS) >= 2


def _rewrite_payload(model, context, descriptions, rationale=None):
    properties = {
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["step", "description"],
                "properties": {
                    "step": {"type": "integer"},
                    "description": {"type": "string"},
                },
            },
        }
    }
    required = ["steps"]
    request_data = {"steps": descriptions}
    if rationale is not None:
        properties["rationale"] = {"type": "string"}
        required.append("rationale")
        request_data["rationale"] = rationale
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": required,
        "properties": properties,
    }
    prompt = (
        "Viết lại riêng các mô tả bước và nhận xét đang bằng tiếng Anh dưới đây bằng tiếng Việt. "
        "Giữ nguyên ý nghĩa, số liệu và công thức. Không sửa hoặc thêm thông tin. "
        "Trả về JSON có danh sách steps, mỗi mục gồm step và description. "
        "Nếu có rationale thì viết lại riêng nhận xét đó. Giữ nguyên ID step tương ứng.\n"
        + json.dumps(request_data, ensure_ascii=False)
    )
    return {
        "model": model,
        "prompt": prompt,
        "think": False,
        "stream": False,
        "keep_alive": "10m",
        "format": schema,
        "options": {
            "temperature": 0,
            "seed": 42,
            "num_ctx": context.num_ctx,
            "num_predict": min(context.num_predict, 600),
        },
    }


def rewrite_display_descriptions(assessed_steps, client, config, rubric_assessment=None):
    """Rewrite eligible display text in one call, changing displayed text only."""
    targets = {
        step.get("step"): step
        for step in assessed_steps
        if isinstance(step, dict)
        and isinstance(step.get("step"), int)
        and not isinstance(step.get("step"), bool)
        and clearly_english(step.get("description"))
    }
    rationale = None
    if isinstance(rubric_assessment, dict) and clearly_english(
        rubric_assessment.get("rationale")
    ):
        rationale = rubric_assessment["rationale"]
    if not targets and rationale is None:
        return

    request = _rewrite_payload(
        config.model,
        config,
        [
            {"step": step_id, "description": step["description"]}
            for step_id, step in targets.items()
        ],
        rationale,
    )
    try:
        response = client.call_model(
            request, config.timeout_seconds, "description_rewrite"
        )
    except Exception:
        response = None

    returned = {}
    returned_rationale = None
    if isinstance(response, dict) and "technical_error" not in response:
        proposal = response.get("proposal")
        entries = proposal.get("steps") if isinstance(proposal, dict) else None
        if isinstance(entries, list):
            counts = {}
            for entry in entries:
                if isinstance(entry, dict):
                    step_id = entry.get("step")
                    if isinstance(step_id, int) and not isinstance(step_id, bool):
                        counts[step_id] = counts.get(step_id, 0) + 1
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                step_id = entry.get("step")
                description = entry.get("description")
                if (
                    step_id in targets
                    and counts.get(step_id) == 1
                    and isinstance(description, str)
                    and description.strip()
                    and not clearly_english(description)
                ):
                    returned[step_id] = description.strip()
        candidate = proposal.get("rationale") if isinstance(proposal, dict) else None
        if (
            rationale is not None
            and isinstance(candidate, str)
            and candidate.strip()
            and not clearly_english(candidate)
        ):
            returned_rationale = candidate.strip()

    for step_id, step in targets.items():
        step["description"] = returned.get(step_id, FALLBACK_DESCRIPTION)
    if rationale is not None:
        rubric_assessment["rationale"] = returned_rationale or FALLBACK_RATIONALE
