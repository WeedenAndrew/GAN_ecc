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
    current_byte = 0
    occupied = 0
    bit_length = 0

    for character in prompt:
        for bit in codebook[character]:
            current_byte = (current_byte << 1) | (bit == "1")
            occupied += 1
            bit_length += 1
            if occupied == 8:
                packed.append(current_byte)
                current_byte = 0
                occupied = 0

    if occupied:
        packed.append(current_byte << (8 - occupied))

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
        raise ValueError("Malformed Huffman JSON packet.") from error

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
        not isinstance(bit_length, int)
        or isinstance(bit_length, bool)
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

    try:
        packed = base64.b64decode(data, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError("Invalid Base64 data.") from error

    if base64.b64encode(packed).decode("ascii") != data:
        raise ValueError("Invalid standard Base64 representation.")

    if len(packed) != (bit_length + 7) // 8:
        raise ValueError("Packed byte length does not match bit length.")

    if bit_length == 0:
        if codebook or data:
            raise ValueError("An empty payload requires empty codes and data.")
        return ""

    if not codebook:
        raise ValueError("A positive bit length requires a codebook.")

    remainder = bit_length % 8
    if remainder and packed[-1] & ((1 << (8 - remainder)) - 1):
        raise ValueError("Trailing padding bits must be zero.")

    decoded = []
    node = root
    for position in range(bit_length):
        byte = packed[position // 8]
        bit = "1" if byte & (1 << (7 - position % 8)) else "0"
        if bit not in node:
            raise ValueError("Encoded data follows an unknown bit path.")
        node = node[bit]
        if None in node:
            decoded.append(node[None])
            node = root

    if node is not root:
        raise ValueError("Encoded data ends with an incomplete code.")

    return "".join(decoded)


def _protected_code_mask(prompt: str) -> bytearray:
    mask = bytearray(len(prompt))
    fence_character = None
    fence_length = 0
    fence_start = 0

    for match in re.finditer(r"[^\n]*(?:\n|$)", prompt):
        if match.start() == match.end():
            continue
        line = match.group().rstrip("\r\n")

        if fence_character is None:
            opening = re.match(r" {0,3}(`{3,}|~{3,})", line)
            if opening:
                run = opening.group(1)
                fence_character = run[0]
                fence_length = len(run)
                fence_start = match.start()
        else:
            closing = re.fullmatch(r" {0,3}([`~]+)[ \t]*", line)
            if closing:
                run = closing.group(1)
                if (
                    len(run) >= fence_length
                    and all(character == fence_character for character in run)
                ):
                    mask[fence_start:match.end()] = (
                        b"\x01" * (match.end() - fence_start)
                    )
                    fence_character = None

    if fence_character is not None:
        mask[fence_start:] = b"\x01" * (len(prompt) - fence_start)

    position = 0
    while position < len(prompt):
        if mask[position] or prompt[position] != "`":
            position += 1
            continue

        opening_start = position
        while position < len(prompt) and prompt[position] == "`":
            position += 1
        run_length = position - opening_start
        search = position
        closing_end = None

        while search < len(prompt) and not mask[search]:
            if prompt[search] != "`":
                search += 1
                continue
            run_start = search
            while search < len(prompt) and prompt[search] == "`":
                search += 1
            if search - run_start == run_length:
                closing_end = search
                break

        if closing_end is None:
            mask[opening_start:] = b"\x01" * (len(prompt) - opening_start)
            break

        mask[opening_start:closing_end] = (
            b"\x01" * (closing_end - opening_start)
        )
        position = closing_end

    return mask


def shorten_prompt(
    prompt: str,
    count_tokens: Callable[[str], int],
    protected: tuple[str, ...] = (),
) -> dict[str, str | int]:
    if not isinstance(prompt, str):
        raise ValueError("Prompt must be a string.")
    if not isinstance(protected, tuple) or any(
        not isinstance(text, str) or not text for text in protected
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
    pattern = re.compile(
        r"\b(?:in order to|due to the fact that|for the purpose of)\b"
    )

    pieces = []
    previous_end = 0
    for match in pattern.finditer(prompt):
        if any(mask[match.start():match.end()]):
            continue
        pieces.append(prompt[previous_end:match.start()])
        pieces.append(replacements[match.group()])
        previous_end = match.end()
    pieces.append(prompt[previous_end:])
    candidate = "".join(pieces)

    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
