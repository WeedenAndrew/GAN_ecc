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
        document = json.loads(
            packet,
            object_pairs_hook=_unique_object,
            parse_constant=_reject_json_constant,
        )
    except (ValueError, RecursionError) as exc:
        raise ValueError("Malformed JSON packet.") from exc

    if not isinstance(document, dict) or set(document) != {
        "codebook",
        "data",
        "bit_length",
    }:
        raise ValueError("Packet must contain exactly the required fields.")

    codebook = document["codebook"]
    data = document["data"]
    bit_length = document["bit_length"]

    if not isinstance(codebook, dict) or not isinstance(data, str):
        raise ValueError("Invalid packet field types.")
    if (
        isinstance(bit_length, bool)
        or not isinstance(bit_length, int)
        or bit_length < 0
    ):
        raise ValueError("Bit length must be a nonnegative integer.")

    root = {}
    terminal = object()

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
            if terminal in node:
                raise ValueError("Codebook contains a prefix collision.")
            node = node.setdefault(bit, {})
        if node:
            raise ValueError("Codebook contains conflicting codes.")
        node[terminal] = character

    if bit_length == 0:
        if codebook or data:
            raise ValueError("Zero bits require an empty codebook and data.")
        return ""

    if not codebook:
        raise ValueError("Positive bit length requires a codebook.")

    try:
        encoded_data = data.encode("ascii")
        decoded_data = base64.b64decode(encoded_data, validate=True)
    except (UnicodeEncodeError, ValueError, binascii.Error) as exc:
        raise ValueError("Invalid Base64 data.") from exc

    if base64.b64encode(decoded_data) != encoded_data:
        raise ValueError("Invalid standard Base64 representation.")

    if len(decoded_data) != (bit_length + 7) // 8:
        raise ValueError("Data length does not match bit length.")

    remainder = bit_length % 8
    if remainder and decoded_data[-1] & ((1 << (8 - remainder)) - 1):
        raise ValueError("Nonzero padding bits.")

    output = []
    node = root
    for index in range(bit_length):
        bit = "1" if decoded_data[index // 8] & (1 << (7 - index % 8)) else "0"
        if bit not in node:
            raise ValueError("Unknown bit path.")
        node = node[bit]
        if terminal in node:
            output.append(node[terminal])
            node = root

    if node is not root:
        raise ValueError("Incomplete final code.")

    return "".join(output)


def _protected_mask(prompt: str, protected: tuple[str, ...]) -> bytearray:
    mask = bytearray(len(prompt))
    fence_mask = bytearray(len(prompt))
    fence_character = None
    fence_length = 0
    offset = 0

    for line in prompt.splitlines(keepends=True):
        content = line.rstrip("\r\n")
        end = offset + len(line)

        if fence_character is not None:
            fence_mask[offset:end] = b"\x01" * len(line)
            closing = (
                r" {0,3}"
                + re.escape(fence_character)
                + "{"
                + str(fence_length)
                + r",}[ \t]*"
            )
            if re.fullmatch(closing, content):
                fence_character = None
                fence_length = 0
        else:
            opening = re.match(r" {0,3}(`{3,}|~{3,})", content)
            if opening:
                run = opening.group(1)
                fence_character = run[0]
                fence_length = len(run)
                fence_mask[offset:end] = b"\x01" * len(line)

        offset = end

    mask[:] = fence_mask
    position = 0

    while position < len(prompt):
        if fence_mask[position] or prompt[position] != "`":
            position += 1
            continue

        opening_start = position
        while (
            position < len(prompt)
            and not fence_mask[position]
            and prompt[position] == "`"
        ):
            position += 1
        opening_length = position - opening_start
        search = position
        closing_end = None

        while search < len(prompt) and not fence_mask[search]:
            if prompt[search] != "`":
                search += 1
                continue
            run_start = search
            while (
                search < len(prompt)
                and not fence_mask[search]
                and prompt[search] == "`"
            ):
                search += 1
            if search - run_start == opening_length:
                closing_end = search
                break

        if closing_end is None:
            mask[opening_start:] = b"\x01" * (len(prompt) - opening_start)
            break

        mask[opening_start:closing_end] = b"\x01" * (
            closing_end - opening_start
        )
        position = closing_end

    for literal in protected:
        start = 0
        while True:
            start = prompt.find(literal, start)
            if start == -1:
                break
            end = start + len(literal)
            mask[start:end] = b"\x01" * len(literal)
            start += 1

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

    mask = _protected_mask(prompt, protected)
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
        start, end = match.span()
        if any(mask[start:end]):
            continue
        pieces.append(prompt[previous_end:start])
        pieces.append(replacements[match.group()])
        previous_end = end
    pieces.append(prompt[previous_end:])
    candidate = "".join(pieces)

    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
