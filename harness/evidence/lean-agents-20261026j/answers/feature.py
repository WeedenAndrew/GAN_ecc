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
                stack.append((node[1], prefix + "1"))
                stack.append((node[0], prefix + "0"))

    packed = bytearray()
    current_byte = 0
    used_bits = 0
    bit_length = 0

    for character in prompt:
        code = codebook[character]
        bit_length += len(code)
        for bit in code:
            current_byte = (current_byte << 1) | (bit == "1")
            used_bits += 1
            if used_bits == 8:
                packed.append(current_byte)
                current_byte = 0
                used_bits = 0

    if used_bits:
        packed.append(current_byte << (8 - used_bits))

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
        payload = json.loads(
            packet,
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
        )
    except (ValueError, RecursionError) as error:
        raise ValueError("Malformed JSON packet.") from error

    if not isinstance(payload, dict) or set(payload) != {
        "codebook", "data", "bit_length"
    }:
        raise ValueError("Invalid packet fields.")

    codebook = payload["codebook"]
    data = payload["data"]
    bit_length = payload["bit_length"]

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
            raise ValueError("Invalid code.")

        node = root
        for bit in code:
            if "character" in node:
                raise ValueError("Code prefix collision.")
            node = node.setdefault(bit, {})
        if node:
            raise ValueError("Duplicate code or code prefix collision.")
        node["character"] = character

    try:
        raw = base64.b64decode(data.encode("ascii"), validate=True)
    except (ValueError, UnicodeError, binascii.Error) as error:
        raise ValueError("Invalid Base64 data.") from error

    if base64.b64encode(raw).decode("ascii") != data:
        raise ValueError("Noncanonical Base64 data.")

    if len(raw) != (bit_length + 7) // 8:
        raise ValueError("Inconsistent byte length.")

    if bit_length == 0:
        if codebook or data:
            raise ValueError("Empty data requires an empty codebook.")
        return ""

    if not codebook:
        raise ValueError("Positive bit length requires a codebook.")

    remainder = bit_length % 8
    if remainder and raw[-1] & ((1 << (8 - remainder)) - 1):
        raise ValueError("Nonzero padding bits.")

    decoded = []
    node = root
    for index in range(bit_length):
        bit = "1" if raw[index // 8] & (1 << (7 - index % 8)) else "0"
        if bit not in node:
            raise ValueError("Unknown bit path.")
        node = node[bit]
        if "character" in node:
            decoded.append(node["character"])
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
        not isinstance(literal, str) or not literal for literal in protected
    ):
        raise ValueError("Protected text must be a tuple of nonempty strings.")

    length = len(prompt)
    fenced = bytearray(length)
    fence_start = None
    fence_character = None
    fence_length = 0

    for match in re.finditer(r"[^\n]*(?:\n|$)", prompt):
        if match.start() == match.end():
            continue
        line = match.group()
        if line.endswith("\n"):
            line = line[:-1]
        if line.endswith("\r"):
            line = line[:-1]

        if fence_start is None:
            opening = re.match(r" {0,3}(`{3,}|~{3,})", line)
            if opening:
                run = opening.group(1)
                fence_start = match.start()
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
            if re.fullmatch(closing_pattern, line):
                end = match.end()
                fenced[fence_start:end] = b"\x01" * (end - fence_start)
                fence_start = None

    if fence_start is not None:
        fenced[fence_start:] = b"\x01" * (length - fence_start)

    blocked = bytearray(fenced)
    inline_start = None
    inline_length = 0

    for match in re.finditer(r"`+", prompt):
        if fenced[match.start()]:
            continue
        run_length = match.end() - match.start()
        if inline_start is None:
            inline_start = match.start()
            inline_length = run_length
        elif run_length == inline_length:
            end = match.end()
            blocked[inline_start:end] = b"\x01" * (end - inline_start)
            inline_start = None

    if inline_start is not None:
        blocked[inline_start:] = b"\x01" * (length - inline_start)

    for literal in protected:
        start = prompt.find(literal)
        while start != -1:
            end = start + len(literal)
            blocked[start:end] = b"\x01" * len(literal)
            start = prompt.find(literal, start + 1)

    prefix = [0]
    for value in blocked:
        prefix.append(prefix[-1] + value)

    replacements = {
        "in order to": "to",
        "due to the fact that": "because",
        "for the purpose of": "for",
    }
    pattern = r"\b(?:in order to|due to the fact that|for the purpose of)\b"
    pieces = []
    previous_end = 0
    for match in re.finditer(pattern, prompt):
        start, end = match.span()
        if prefix[end] != prefix[start]:
            continue
        pieces.append(prompt[previous_end:start])
        pieces.append(replacements[match.group()])
        previous_end = end

    pieces.append(prompt[previous_end:])
    candidate = "".join(pieces)
    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
