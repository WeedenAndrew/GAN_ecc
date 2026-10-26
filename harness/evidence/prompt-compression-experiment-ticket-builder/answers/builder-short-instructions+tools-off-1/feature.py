from typing import Callable
import base64
import binascii
import heapq
import json
import re
from collections import Counter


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
        raise ValueError("Prompts must be strings.")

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
        stack = [(heap[0][2], "")]
        while stack:
            node, code = stack.pop()
            if isinstance(node, str):
                codebook[node] = code or "0"
            else:
                left, right = node
                stack.append((right, code + "1"))
                stack.append((left, code + "0"))

    packed = bytearray()
    accumulator = 0
    occupied = 0
    bit_length = 0
    for character in prompt:
        for bit in codebook[character]:
            accumulator = (accumulator << 1) | (bit == "1")
            occupied += 1
            bit_length += 1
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


def huffman_decode(packet: str) -> str:
    if not isinstance(packet, str):
        raise ValueError("Packet must be a string.")

    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Repeated JSON object key.")
            result[key] = value
        return result

    def invalid_constant(value):
        raise ValueError("Invalid JSON constant.")

    try:
        parsed = json.loads(
            packet,
            object_pairs_hook=unique_object,
            parse_constant=invalid_constant,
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
            raise ValueError("Invalid code.")

        node = root
        for bit in code:
            if None in node:
                raise ValueError("Prefix collision.")
            node = node.setdefault(bit, {})
        if node:
            raise ValueError("Duplicate code or prefix collision.")
        node[None] = character

    try:
        raw = base64.b64decode(data, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError("Invalid Base64 data.") from error
    if base64.b64encode(raw).decode("ascii") != data:
        raise ValueError("Invalid Base64 representation.")

    if len(raw) != (bit_length + 7) // 8:
        raise ValueError("Inconsistent byte length.")

    if bit_length == 0:
        if codebook or data:
            raise ValueError("Empty streams require an empty codebook and data.")
        return ""

    if not codebook:
        raise ValueError("Nonempty streams require a codebook.")

    remainder = bit_length % 8
    if remainder and raw[-1] & ((1 << (8 - remainder)) - 1):
        raise ValueError("Nonzero padding bits.")

    result = []
    node = root
    for index in range(bit_length):
        bit = "1" if raw[index // 8] & (1 << (7 - index % 8)) else "0"
        if bit not in node:
            raise ValueError("Unknown bit path.")
        node = node[bit]
        if None in node:
            result.append(node[None])
            node = root

    if node is not root:
        raise ValueError("Incomplete final code.")
    return "".join(result)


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

    length = len(prompt)
    mask = bytearray(length)
    fence_ranges = []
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
                opening_start = offset
                fence_character = match.group(1)[0]
                fence_length = len(match.group(1))
        else:
            closing_pattern = (
                r" {0,3}"
                + re.escape(fence_character)
                + "{"
                + str(fence_length)
                + r",}[ \t]*"
            )
            if re.fullmatch(closing_pattern, body):
                fence_ranges.append((opening_start, offset + len(line)))
                opening_start = None
        offset += len(line)

    if opening_start is not None:
        fence_ranges.append((opening_start, length))

    for start, end in fence_ranges:
        mask[start:end] = b"\x01" * (end - start)

    outside_ranges = []
    position = 0
    for start, end in fence_ranges:
        if position < start:
            outside_ranges.append((position, start))
        position = end
    if position < length:
        outside_ranges.append((position, length))

    unmatched = False
    for start, end in outside_ranges:
        runs = list(re.finditer(r"`+", prompt[start:end]))
        index = 0
        while index < len(runs):
            opening = runs[index]
            run_length = opening.end() - opening.start()
            closing_index = index + 1
            while closing_index < len(runs):
                closing = runs[closing_index]
                if closing.end() - closing.start() == run_length:
                    break
                closing_index += 1

            protected_start = start + opening.start()
            if closing_index == len(runs):
                mask[protected_start:] = b"\x01" * (length - protected_start)
                unmatched = True
                break

            protected_end = start + runs[closing_index].end()
            mask[protected_start:protected_end] = (
                b"\x01" * (protected_end - protected_start)
            )
            index = closing_index + 1
        if unmatched:
            break

    for literal in protected:
        position = prompt.find(literal)
        while position != -1:
            end = position + len(literal)
            mask[position:end] = b"\x01" * len(literal)
            position = prompt.find(literal, position + 1)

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
        start, end = match.span()
        if not any(mask[start:end]):
            pieces.append(prompt[position:start])
            pieces.append(replacements[match.group()])
            position = end
    pieces.append(prompt[position:])
    candidate = "".join(pieces)

    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
