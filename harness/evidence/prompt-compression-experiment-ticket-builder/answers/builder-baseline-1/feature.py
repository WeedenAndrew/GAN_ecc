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
    if isinstance(original_tokens, bool) or not isinstance(original_tokens, int):
        raise ValueError("Token counts must be nonnegative integers.")
    if original_tokens < 0:
        raise ValueError("Token counts must be nonnegative integers.")

    candidate_tokens = count_tokens(candidate)
    if isinstance(candidate_tokens, bool) or not isinstance(candidate_tokens, int):
        raise ValueError("Token counts must be nonnegative integers.")
    if candidate_tokens < 0:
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

    frequencies = Counter(prompt)
    heap = [
        (frequency, ord(character), character)
        for character, frequency in frequencies.items()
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
    except (ValueError, RecursionError) as exc:
        raise ValueError("Malformed Huffman packet.") from exc

    if not isinstance(parsed, dict) or set(parsed) != {
        "codebook",
        "data",
        "bit_length",
    }:
        raise ValueError("Packet must contain exactly the required fields.")

    codebook = parsed["codebook"]
    data = parsed["data"]
    bit_length = parsed["bit_length"]

    if not isinstance(codebook, dict) or not isinstance(data, str):
        raise ValueError("Invalid codebook or data type.")
    if (
        isinstance(bit_length, bool)
        or not isinstance(bit_length, int)
        or bit_length < 0
    ):
        raise ValueError("Bit length must be a nonnegative integer.")

    root = {}
    for character, code in codebook.items():
        if not isinstance(character, str) or len(character) != 1:
            raise ValueError("Codebook keys must be single characters.")
        if (
            not isinstance(code, str)
            or not code
            or any(bit not in "01" for bit in code)
        ):
            raise ValueError("Codes must be nonempty binary strings.")

        node = root
        for bit in code:
            if None in node:
                raise ValueError("Codebook contains a prefix collision.")
            node = node.setdefault(bit, {})
        if node:
            raise ValueError("Codebook contains conflicting codes.")
        node[None] = character

    if bit_length == 0:
        if codebook or data:
            raise ValueError("An empty payload requires an empty codebook and data.")
        return ""

    if not codebook:
        raise ValueError("A nonempty payload requires a codebook.")

    try:
        raw = base64.b64decode(data.encode("ascii"), validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise ValueError("Invalid Base64 data.") from exc

    if base64.b64encode(raw).decode("ascii") != data:
        raise ValueError("Invalid Base64 encoding.")
    if len(raw) != (bit_length + 7) // 8:
        raise ValueError("Encoded data length does not match bit length.")

    remainder = bit_length % 8
    if remainder and raw[-1] & ((1 << (8 - remainder)) - 1):
        raise ValueError("Trailing padding bits must be zero.")

    characters = []
    node = root
    for position in range(bit_length):
        bit = "1" if raw[position // 8] & (1 << (7 - position % 8)) else "0"
        if bit not in node:
            raise ValueError("Payload contains an unknown bit path.")
        node = node[bit]
        if None in node:
            characters.append(node[None])
            node = root

    if node is not root:
        raise ValueError("Payload ends with an incomplete code.")

    return "".join(characters)


def _protected_characters(prompt: str, protected: tuple[str, ...]) -> bytearray:
    length = len(prompt)
    mask = bytearray(length)

    fence_character = None
    fence_length = 0
    fence_start = 0
    offset = 0

    for line in prompt.splitlines(keepends=True):
        content = line.rstrip("\r\n")
        if fence_character is None:
            opening = re.match(r" {0,3}(`{3,}|~{3,})", content)
            if opening:
                run = opening.group(1)
                fence_character = run[0]
                fence_length = len(run)
                fence_start = offset
        else:
            closing = re.fullmatch(r" {0,3}([`~]+)[ \t]*", content)
            if closing:
                run = closing.group(1)
                if (
                    len(run) >= fence_length
                    and all(character == fence_character for character in run)
                ):
                    end = offset + len(line)
                    mask[fence_start:end] = b"\x01" * (end - fence_start)
                    fence_character = None
        offset += len(line)

    if fence_character is not None:
        mask[fence_start:] = b"\x01" * (length - fence_start)

    runs = [
        match
        for match in re.finditer(r"`+", prompt)
        if not any(mask[match.start():match.end()])
    ]
    index = 0
    while index < len(runs):
        opening = runs[index]
        closing_index = index + 1
        while closing_index < len(runs):
            if len(runs[closing_index].group()) == len(opening.group()):
                break
            closing_index += 1

        if closing_index == len(runs):
            start = opening.start()
            mask[start:] = b"\x01" * (length - start)
            break

        start = opening.start()
        end = runs[closing_index].end()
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
        not isinstance(value, str) or not value for value in protected
    ):
        raise ValueError("Protected text must be a tuple of nonempty strings.")

    mask = _protected_characters(prompt, protected)
    replacements = {
        "in order to": "to",
        "due to the fact that": "because",
        "for the purpose of": "for",
    }
    pattern = re.compile(
        r"\b(?:in order to|due to the fact that|for the purpose of)\b"
    )

    parts = []
    previous_end = 0
    for match in pattern.finditer(prompt):
        if any(mask[match.start():match.end()]):
            continue
        parts.append(prompt[previous_end:match.start()])
        parts.append(replacements[match.group()])
        previous_end = match.end()
    parts.append(prompt[previous_end:])
    candidate = "".join(parts)

    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
