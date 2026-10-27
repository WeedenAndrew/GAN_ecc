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
        raise ValueError("Prompts must be strings.")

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
        (frequency, ord(character), (character, None, None))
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
                (None, left, right),
            ),
        )

    codebook = {}
    if heap:
        stack = [(heap[0][2], "")]
        while stack:
            node, prefix = stack.pop()
            character, left, right = node
            if character is not None:
                codebook[character] = prefix or "0"
            else:
                stack.append((right, prefix + "1"))
                stack.append((left, prefix + "0"))

    packed = bytearray()
    accumulator = 0
    used = 0
    bit_length = 0
    for character in prompt:
        for bit in codebook[character]:
            accumulator = (accumulator << 1) | (bit == "1")
            used += 1
            bit_length += 1
            if used == 8:
                packed.append(accumulator)
                accumulator = 0
                used = 0
    if used:
        packed.append(accumulator << (8 - used))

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
                raise ValueError("Code prefix collision.")
            node = node.setdefault(bit, {})
        if node:
            raise ValueError("Duplicate code or code prefix collision.")
        node["character"] = character

    try:
        packed = base64.b64decode(data, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError("Invalid Base64 data.") from error

    if len(packed) != (bit_length + 7) // 8:
        raise ValueError("Packed byte length does not match bit length.")

    if bit_length == 0:
        if codebook or data:
            raise ValueError("Empty input requires an empty codebook and data.")
        return ""

    if not codebook:
        raise ValueError("Positive bit length requires a codebook.")

    padding = (-bit_length) % 8
    if padding and packed[-1] & ((1 << padding) - 1):
        raise ValueError("Nonzero trailing padding bits.")

    decoded = []
    node = root
    for index in range(bit_length):
        bit = "1" if packed[index // 8] & (1 << (7 - index % 8)) else "0"
        if bit not in node:
            raise ValueError("Unknown bit path.")
        node = node[bit]
        if "character" in node:
            decoded.append(node["character"])
            node = root

    if node is not root:
        raise ValueError("Incomplete final code.")

    return "".join(decoded)


def _protected_code_mask(prompt: str) -> bytearray:
    mask = bytearray(len(prompt))
    fences = []
    opening_character = None
    opening_length = 0
    opening_start = 0
    offset = 0

    for line in prompt.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        if opening_character is None:
            match = re.match(r" {0,3}(`{3,}|~{3,})", body)
            if match is not None:
                run = match.group(1)
                opening_character = run[0]
                opening_length = len(run)
                opening_start = offset
        else:
            closing_pattern = (
                r" {0,3}"
                + re.escape(opening_character)
                + "{"
                + str(opening_length)
                + r",}[ \t]*"
            )
            if re.fullmatch(closing_pattern, body) is not None:
                fences.append((opening_start, offset + len(line)))
                opening_character = None
        offset += len(line)

    if opening_character is not None:
        fences.append((opening_start, len(prompt)))

    for start, end in fences:
        mask[start:end] = b"\x01" * (end - start)

    segments = []
    start = 0
    for fence_start, fence_end in fences:
        segments.append((start, fence_start))
        start = fence_end
    segments.append((start, len(prompt)))

    for start, end in segments:
        opening = None
        for match in re.finditer(r"`+", prompt, 0) if False else re.finditer(
            r"`+", prompt[start:end]
        ):
            run_start = start + match.start()
            run_end = start + match.end()
            run_length = run_end - run_start
            if opening is None:
                opening = (run_start, run_length)
            elif run_length == opening[1]:
                mask[opening[0]:run_end] = b"\x01" * (run_end - opening[0])
                opening = None
        if opening is not None:
            mask[opening[0]:] = b"\x01" * (len(prompt) - opening[0])
            break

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

    mask = _protected_code_mask(prompt)
    for literal in protected:
        start = prompt.find(literal)
        while start != -1:
            end = start + len(literal)
            mask[start:end] = b"\x01" * len(literal)
            start = prompt.find(literal, start + 1)

    replacements = {
        "in order to": "to",
        "due to the fact that": "because",
        "for the purpose of": "for",
    }
    pattern = r"\b(?:in order to|due to the fact that|for the purpose of)\b"
    pieces = []
    previous = 0
    for match in re.finditer(pattern, prompt):
        start, end = match.span()
        if not any(mask[start:end]):
            pieces.append(prompt[previous:start])
            pieces.append(replacements[match.group(0)])
            previous = end
    pieces.append(prompt[previous:])
    candidate = "".join(pieces)

    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
