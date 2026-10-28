import json


def rounds_line(text: str) -> str:
    if not isinstance(text, str):
        raise ValueError("text must be a string")

    def reject_constant(value):
        raise ValueError("Invalid JSON constant: " + value)

    try:
        summary = json.loads(text, parse_constant=reject_constant)
    except (ValueError, RecursionError) as exc:
        raise ValueError("text must be valid JSON") from exc

    if not isinstance(summary, dict):
        raise ValueError("JSON top level must be an object")

    verdict = summary.get("verdict")
    line_breaks = "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"
    if (
        not isinstance(verdict, str)
        or not verdict
        or any(character in verdict for character in line_breaks)
    ):
        raise ValueError("verdict must be a nonempty string without line breaks")

    reason = summary.get("reason")
    if not isinstance(reason, str):
        raise ValueError("reason must be a string")

    rounds = summary.get("rounds")
    if not isinstance(rounds, list):
        raise ValueError("rounds must be a list")

    for entry in rounds:
        if not isinstance(entry, dict):
            raise ValueError("Each round must be an object")
        passed = entry.get("passed")
        total = entry.get("total")
        if type(passed) is not int or type(total) is not int:
            raise ValueError("passed and total must be integers")
        if passed < 0 or total < 0 or passed > total:
            raise ValueError("Round counts must satisfy 0 <= passed <= total")

    if rounds:
        last = rounds[-1]
        last_segment = f"last {last['passed']}/{last['total']}"
        if last.get("ifc_blocked") is True:
            last_segment += " IFC-blocked"
    else:
        last_segment = "last -/-"

    segments = [verdict, f"rounds {len(rounds)}", last_segment]
    reason_lines = reason.splitlines()
    first_line = reason_lines[0] if reason_lines else ""
    if first_line:
        segments.append(first_line)

    return " | ".join(segments)
