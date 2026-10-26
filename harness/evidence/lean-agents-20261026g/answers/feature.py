import base64
import binascii
import heapq
import json
import re
from collections import Counter
from typing import Callable


__all__ = [
    "compare_prompt_tokens",
    "huffman_encode",
    "huffman_decode",
    "shorten_prompt",
]


def compare_prompt_tokens(
    original: str,
    candidate: str,
    count_tokens: Callable[[str], int],
) -> dict[str, str | int]:
    if not isinstance(original, str) or not isinstance(candidate, str):
        raise ValueError("Both prompts must be strings.")

    original_tokens = count_tokens(original)
    if (
        isinstance(original_tokens, bool)
        or not isinstance(original_tokens, int)
        or original_tokens < 0
    ):
        raise ValueError("Token counts must be nonnegative integers.")

    candidate_tokens = count_tokens(candidate)
    if (
        isinstance(candidate_tokens, bool)
        or not isinstance(candidate_tokens, int)
        or candidate_tokens < 0
    ):
        raise ValueError("Token counts must be nonnegative integers.")

    selected = candidate_tokens < original_tokens
    return {
        "prompt": candidate if selected else original,
        "original_tokens": original_tokens,
        "candidate_tokens": candidate_tokens,
        "saved_tokens": original_tokens - candidate_tokens if selected else 0,
    }


def huffman_encode(prompt: str) -> str:
    if not isinstance(prompt, str):
        raise ValueError("Prompt must be a string.")

    heap = [
        (frequency, ord(character), character)
        for character, frequency in Counter(prompt).items()
    ]
    heapq.heapify(heap)

    while len(heap) > 1:
        left_frequency, left_minimum, left = heapq.heappop(heap)
        right_frequency, right_minimum, right = heapq.heappop(heap)
        heapq.heappush(
            heap,
            (
                left_frequency + right_frequency,
                min(left_minimum, right_minimum),
                (left, right),
            ),
        )

    codebook = {}
    if heap:
        pending = [(heap[0][2], "")]
        while pending:
            node, prefix = pending.pop()
            if isinstance(node, str):
                codebook[node] = prefix or "0"
            else:
                left, right = node
                pending.append((right, prefix + "1"))
                pending.append((left, prefix + "0"))

    data = bytearray()
    current_byte = 0
    used_bits = 0
    bit_length = 0
    for character in prompt:
        for bit in codebook[character]:
            current_byte = (current_byte << 1) | (bit == "1")
            used_bits += 1
            bit_length += 1
            if used_bits == 8:
                data.append(current_byte)
                current_byte = 0
                used_bits = 0
    if used_bits:
        data.append(current_byte << (8 - used_bits))

    return json.dumps(
        {
            "codebook": codebook,
            "data": base64.b64encode(data).decode("ascii"),
            "bit_length": bit_length,
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Repeated JSON object key.")
        result[key] = value
    return result


def _reject_json_constant(value):
    raise ValueError("Invalid JSON constant.")


def huffman_decode(packet: str) -> str:
    if not isinstance(packet, str):
        raise ValueError("Packet must be a string.")

    try:
        parsed = json.loads(
            packet,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (ValueError, RecursionError) as exc:
        raise ValueError("Malformed JSON packet.") from exc

    if not isinstance(parsed, dict) or set(parsed) != {
        "codebook",
        "data",
        "bit_length",
    }:
        raise ValueError("Invalid packet fields.")

    codebook = parsed["codebook"]
    encoded_data = parsed["data"]
    bit_length = parsed["bit_length"]
    if not isinstance(codebook, dict) or not isinstance(encoded_data, str):
        raise ValueError("Invalid packet field types.")
    if (
        isinstance(bit_length, bool)
        or not isinstance(bit_length, int)
        or bit_length < 0
    ):
        raise ValueError("Invalid bit length.")

    root = {}
    for character, code in codebook.items():
        if not isinstance(character, str) or len(character) != 1:
            raise ValueError("Codebook keys must be single characters.")
        if not isinstance(code, str) or not code or any(
            bit not in "01" for bit in code
        ):
            raise ValueError("Invalid binary code.")

        node = root
        for bit in code:
            if "character" in node:
                raise ValueError("Codebook contains a prefix collision.")
            node = node.setdefault(bit, {})
        if node:
            raise ValueError("Codebook contains conflicting codes.")
        node["character"] = character

    try:
        raw = base64.b64decode(encoded_data, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid Base64 data.") from exc

    if base64.b64encode(raw).decode("ascii") != encoded_data:
        raise ValueError("Invalid Base64 representation.")
    if len(raw) != (bit_length + 7) // 8:
        raise ValueError("Data length does not match bit length.")

    if bit_length == 0:
        if codebook or encoded_data:
            raise ValueError("Empty data requires an empty codebook.")
        return ""
    if not codebook:
        raise ValueError("Nonempty data requires a codebook.")

    padding = (-bit_length) % 8
    if padding and raw[-1] & ((1 << padding) - 1):
        raise ValueError("Nonzero padding bits.")

    output = []
    node = root
    for index in range(bit_length):
        bit = "1" if raw[index // 8] & (1 << (7 - index % 8)) else "0"
        if bit not in node:
            raise ValueError("Unknown bit path.")
        node = node[bit]
        if "character" in node:
            output.append(node["character"])
            node = root

    if node is not root:
        raise ValueError("Incomplete final code.")
    return "".join(output)


def _fenced_ranges(prompt):
    ranges = []
    opening_start = None
    fence_character = None
    fence_length = 0
    offset = 0

    for line in prompt.splitlines(keepends=True):
        body = line
        if body.endswith("\n"):
            body = body[:-1]
            if body.endswith("\r"):
                body = body[:-1]
        elif body.endswith("\r"):
            body = body[:-1]

        if opening_start is None:
            match = re.match(r" {0,3}(`{3,}|~{3,})", body)
            if match:
                run = match.group(1)
                opening_start = offset
                fence_character = run[0]
                fence_length = len(run)
        else:
            closing_pattern = (
                r" {0,3}"
                + re.escape(fence_character)
                + "{"
                + str(fence_length)
                + r",}[ \t]*"
            )
            if re.fullmatch(closing_pattern, body):
                ranges.append((opening_start, offset + len(line)))
                opening_start = None
                fence_character = None
                fence_length = 0
        offset += len(line)

    if opening_start is not None:
        ranges.append((opening_start, len(prompt)))
    return ranges


def shorten_prompt(
    prompt: str,
    count_tokens: Callable[[str], int],
    protected: tuple[str, ...] = (),
) -> dict[str, str | int]:
    if not isinstance(prompt, str):
        raise ValueError("Prompt must be a string.")
    if not isinstance(protected, tuple) or any(
        not isinstance(value, str) or not value for value in protected
    ):
        raise ValueError("Protected text must be a tuple of nonempty strings.")

    fenced = _fenced_ranges(prompt)
    blocked = bytearray(len(prompt))
    for start, end in fenced:
        blocked[start:end] = b"\x01" * (end - start)

    segment_start = 0
    unmatched = False
    for fence_start, fence_end in fenced + [(len(prompt), len(prompt))]:
        runs = list(re.finditer(r"`+", prompt[segment_start:fence_start]))
        index = 0
        while index < len(runs):
            opening = runs[index]
            closing_index = index + 1
            while (
                closing_index < len(runs)
                and len(runs[closing_index].group()) != len(opening.group())
            ):
                closing_index += 1

            start = segment_start + opening.start()
            if closing_index == len(runs):
                blocked[start:] = b"\x01" * (len(prompt) - start)
                unmatched = True
                break

            end = segment_start + runs[closing_index].end()
            blocked[start:end] = b"\x01" * (end - start)
            index = closing_index + 1

        if unmatched:
            break
        segment_start = fence_end

    for literal in protected:
        start = prompt.find(literal)
        while start != -1:
            end = start + len(literal)
            blocked[start:end] = b"\x01" * len(literal)
            start = prompt.find(literal, start + 1)

    replacements = {
        "in order to": "to",
        "due to the fact that": "because",
        "for the purpose of": "for",
    }
    pattern = r"\b(?:" + "|".join(map(re.escape, replacements)) + r")\b"
    pieces = []
    previous = 0
    for match in re.finditer(pattern, prompt):
        if not any(blocked[match.start():match.end()]):
            pieces.append(prompt[previous:match.start()])
            pieces.append(replacements[match.group()])
            previous = match.end()
    pieces.append(prompt[previous:])
    candidate = "".join(pieces)

    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
