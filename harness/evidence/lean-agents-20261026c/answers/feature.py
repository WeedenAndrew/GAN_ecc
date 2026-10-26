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
        not isinstance(original_tokens, int)
        or isinstance(original_tokens, bool)
        or original_tokens < 0
    ):
        raise ValueError("Token counts must be nonnegative integers.")

    candidate_tokens = count_tokens(candidate)
    if (
        not isinstance(candidate_tokens, int)
        or isinstance(candidate_tokens, bool)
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
        stack = [(heap[0][2], "")]
        while stack:
            node, prefix = stack.pop()
            if isinstance(node, str):
                codebook[node] = prefix or "0"
            else:
                left, right = node
                stack.append((right, prefix + "1"))
                stack.append((left, prefix + "0"))

    packed = bytearray()
    accumulator = 0
    occupied = 0
    bit_length = 0
    for character in prompt:
        code = codebook[character]
        bit_length += len(code)
        for bit in code:
            accumulator = (accumulator << 1) | (bit == "1")
            occupied += 1
            if occupied == 8:
                packed.append(accumulator)
                accumulator = 0
                occupied = 0

    if occupied:
        packed.append(accumulator << (8 - occupied))

    return json.dumps(
        {
            "codebook": codebook,
            "data": base64.b64encode(packed).decode("ascii"),
            "bit_length": bit_length,
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )


def _unique_json_object(pairs):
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
            object_pairs_hook=_unique_json_object,
            parse_constant=_reject_json_constant,
        )
    except (ValueError, RecursionError) as error:
        raise ValueError("Malformed JSON packet.") from error

    if not isinstance(parsed, dict) or set(parsed) != {
        "codebook",
        "data",
        "bit_length",
    }:
        raise ValueError("Invalid packet fields.")

    codebook = parsed["codebook"]
    data = parsed["data"]
    bit_length = parsed["bit_length"]

    if not isinstance(codebook, dict) or not isinstance(data, str):
        raise ValueError("Invalid packet field types.")
    if (
        not isinstance(bit_length, int)
        or isinstance(bit_length, bool)
        or bit_length < 0
    ):
        raise ValueError("Invalid bit length.")

    root = {}
    for character, code in codebook.items():
        if not isinstance(character, str) or len(character) != 1:
            raise ValueError("Codebook keys must be single characters.")
        if (
            not isinstance(code, str)
            or not code
            or any(bit not in "01" for bit in code)
        ):
            raise ValueError("Invalid binary code.")

        node = root
        for bit in code:
            if "character" in node:
                raise ValueError("Prefix collision.")
            node = node.setdefault(bit, {})
        if node:
            raise ValueError("Duplicate code or prefix collision.")
        node["character"] = character

    try:
        raw = base64.b64decode(data.encode("ascii"), validate=True)
    except (UnicodeError, ValueError, binascii.Error) as error:
        raise ValueError("Invalid Base64 data.") from error

    if bit_length == 0:
        if codebook or data:
            raise ValueError("Empty packets require empty codebook and data.")
        return ""

    if not codebook:
        raise ValueError("Positive bit length requires a codebook.")
    if len(raw) != (bit_length + 7) // 8:
        raise ValueError("Inconsistent byte length.")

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


def _protected_positions(prompt: str, protected: tuple[str, ...]) -> bytearray:
    mask = bytearray(len(prompt))
    fence_character = None
    fence_length = 0
    offset = 0

    for line in prompt.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        end = offset + len(line)

        if fence_character is not None:
            mask[offset:end] = b"\x01" * len(line)
            closing = re.fullmatch(r" {0,3}(`+|~+)[ \t]*", body)
            if (
                closing
                and closing.group(1)[0] == fence_character
                and len(closing.group(1)) >= fence_length
            ):
                fence_character = None
                fence_length = 0
        else:
            opening = re.match(r" {0,3}(`{3,}|~{3,})", body)
            if opening:
                run = opening.group(1)
                fence_character = run[0]
                fence_length = len(run)
                mask[offset:end] = b"\x01" * len(line)
        offset = end

    runs = [
        match
        for match in re.finditer(r"`+", prompt)
        if not any(mask[match.start():match.end()])
    ]

    next_equal = [None] * len(runs)
    latest = {}
    for index in range(len(runs) - 1, -1, -1):
        length = runs[index].end() - runs[index].start()
        next_equal[index] = latest.get(length)
        latest[length] = index

    index = 0
    while index < len(runs):
        opening = runs[index]
        closing_index = next_equal[index]
        if closing_index is None:
            start = opening.start()
            mask[start:] = b"\x01" * (len(prompt) - start)
            break
        end = runs[closing_index].end()
        start = opening.start()
        mask[start:end] = b"\x01" * (end - start)
        index = closing_index + 1

    for literal in protected:
        start = prompt.find(literal)
        while start != -1:
            end = start + len(literal)
            mask[start:end] = b"\x01" * len(literal)
            start = prompt.find(literal, start + 1)

    return mask


def shorten_prompt(
    prompt: str,
    count_tokens: Callable[[str], int],
    protected: tuple[str, ...] = (),
) -> dict[str, str | int]:
    if not isinstance(prompt, str):
        raise ValueError("Prompt must be a string.")
    if not isinstance(protected, tuple) or any(
        not isinstance(literal, str) or not literal for literal in protected
    ):
        raise ValueError("Protected text must be a tuple of nonempty strings.")

    mask = _protected_positions(prompt, protected)
    replacements = {
        "in order to": "to",
        "due to the fact that": "because",
        "for the purpose of": "for",
    }
    pattern = re.compile(
        r"\b(?:in order to|due to the fact that|for the purpose of)\b"
    )

    pieces = []
    position = 0
    for match in pattern.finditer(prompt):
        if any(mask[match.start():match.end()]):
            continue
        pieces.append(prompt[position:match.start()])
        pieces.append(replacements[match.group()])
        position = match.end()
    pieces.append(prompt[position:])
    candidate = "".join(pieces)

    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
