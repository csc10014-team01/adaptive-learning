"""Shared, lossless normalization for a supported count plus its unit."""

import re


_UNIT_GROUPS = (
    ("number", r"số(?:\s+tự\s+nhiên)?"),
    ("ways", r"cách(?:\s+(?:đi|chọn|xếp|sắp\s+xếp|trao\s+giải))?"),
    ("bundle", r"bộ"),
    ("option", r"phương\s+án|lựa\s+chọn"),
    ("path", r"đường\s+đi"),
    ("group", r"nhóm"),
    ("pair", r"cặp"),
    ("person", r"người|học\s+sinh"),
    ("book", r"quyển(?:\s+sách)?"),
    ("marble", r"viên\s+bi"),
    ("flower", r"bông\s+hoa"),
    ("ticket", r"vé"),
    ("string", r"chuỗi"),
    ("code", r"mã"),
    ("result", r"kết\s+quả"),
)
_UNIT_SUFFIX = re.compile(
    r"^(?P<expression>.+?)\s+(?P<unit>"
    + "|".join(f"(?:{pattern})" for _, pattern in _UNIT_GROUPS)
    + r")(?:\s+ạ)?[.!?]*$",
    re.IGNORECASE,
)


def strip_counting_unit(text):
    """Return (whole expression, category) only for an anchored unit suffix."""
    match = _UNIT_SUFFIX.fullmatch(text.strip())
    if not match:
        return None, None
    unit = match.group("unit")
    category = next(
        category for category, pattern in _UNIT_GROUPS
        if re.fullmatch(pattern, unit, re.IGNORECASE)
    )
    return match.group("expression").strip(), category


def counting_unit_category(text):
    """Return the category of a supported trailing unit, if present."""
    _, category = strip_counting_unit(text)
    return category
