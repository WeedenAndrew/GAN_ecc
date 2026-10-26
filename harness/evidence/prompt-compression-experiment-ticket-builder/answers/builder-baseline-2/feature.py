import base64
import binascii
import heapq
import json
import re
from collections import Counter
from typing import Callable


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
        code = codebook[character]
        bit_length += len(code)
        for bit in code:
            current_byte = (current_byte << 1) | (bit == "1")
            occupied += 1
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

    def reject_constant(value):
        raise ValueError("Invalid JSON constant.")

    try:
        parsed = json.loads(
            packet,
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
    except (ValueError, TypeError, RecursionError, OverflowError) as exc:
        raise ValueError("Malformed JSON packet.") from exc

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
                raise ValueError("A code is a prefix of another code.")
            node = node.setdefault(bit, {})
        if node:
            raise ValueError("Duplicate or conflicting code.")
        node[None] = character

    try:
        encoded_data = data.encode("ascii")
        raw = base64.b64decode(encoded_data, validate=True)
    except (UnicodeError, ValueError, binascii.Error) as exc:
        raise ValueError("Invalid Base64 data.") from exc

    if base64.b64encode(raw) != encoded_data:
        raise ValueError("Invalid Base64 encoding.")

    if len(raw) != (bit_length + 7) // 8:
        raise ValueError("Data length does not match bit length.")

    if bit_length == 0:
        if codebook or data:
            raise ValueError("Zero bits require an empty codebook and data.")
        return ""

    if not codebook:
        raise ValueError("Positive bit length requires a codebook.")

    remainder = bit_length % 8
    if remainder and raw[-1] & ((1 << (8 - remainder)) - 1):
        raise ValueError("Padding bits must be zero.")

    decoded = []
    node = root
    for position in range(bit_length):
        bit = "1" if raw[position // 8] & (1 << (7 - position % 8)) else "0"
        if bit not in node:
            raise ValueError("Unknown bit path.")
        node = node[bit]
        if None in node:
            decoded.append(node[None])
            node = root

    if node is not root:
        raise ValueError("Incomplete final code.")

    return "".join(decoded)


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

    length = len(prompt)
    mask = bytearray(length)

    def protect(start, end):
        mask[start:end] = b"\x01" * (end - start)

    fence_character = None
    fence_length = 0
    fence_start = 0
    offset = 0

    for line in prompt.splitlines(keepends=True):
        body = line.rstrip("\r\n")
        if fence_character is None:
            opening = re.match(r" {0,3}(`{3,}|~{3,})", body)
            if opening is not None:
                run = opening.group(1)
                fence_character = run[0]
                fence_length = len(run)
                fence_start = offset
        else:
            closing = re.fullmatch(
                r" {0,3}"
                + re.escape(fence_character)
                + r"{"
                + str(fence_length)
                + r",}[ \t]*",
                body,
            )
            if closing is not None:
                protect(fence_start, offset + len(line))
                fence_character = None

        offset += len(line)

    if fence_character is not None:
        protect(fence_start, length)

    position = 0
    while position < length:
        if mask[position] or prompt[position] != "`":
            position += 1
            continue

        opening_end = position
        while (
            opening_end < length
            and not mask[opening_end]
            and prompt[opening_end] == "`"
        ):
            opening_end += 1
        run_length = opening_end - position

        search = opening_end
        closing_end = None
        while search < length:
            if mask[search]:
                search += 1
                continue
            if prompt[search] != "`":
                search += 1
                continue
            run_end = search
            while (
                run_end < length
                and not mask[run_end]
                and prompt[run_end] == "`"
            ):
                run_end += 1
            if run_end - search == run_length:
                closing_end = run_end
                break
            search = run_end

        if closing_end is None:
            protect(position, length)
            break
        protect(position, closing_end)
        position = closing_end

    for literal in protected:
        search = 0
        while True:
            start = prompt.find(literal, search)
            if start == -1:
                break
            protect(start, start + len(literal))
            search = start + 1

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
        if not any(mask[start:end]):
            pieces.append(prompt[previous_end:start])
            pieces.append(replacements[match.group(0)])
            previous_end = end
    pieces.append(prompt[previous_end:])
    candidate = "".join(pieces)

    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
