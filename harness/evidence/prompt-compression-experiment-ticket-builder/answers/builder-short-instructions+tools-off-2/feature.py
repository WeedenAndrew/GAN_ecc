from typing import Callable
import base64
import binascii
import heapq
import json
import re
from collections import Counter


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
        first_frequency, first_minimum, first = heapq.heappop(heap)
        second_frequency, second_minimum, second = heapq.heappop(heap)
        heapq.heappush(
            heap,
            (
                first_frequency + second_frequency,
                min(first_minimum, second_minimum),
                (first, second),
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
    used_bits = 0
    bit_length = 0
    for character in prompt:
        for bit in codebook[character]:
            current_byte = (current_byte << 1) | (bit == "1")
            used_bits += 1
            bit_length += 1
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
        parsed = json.loads(
            packet,
            object_pairs_hook=unique_object,
            parse_constant=reject_constant,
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
            node = node.setdefault(int(bit), {})
        if node:
            raise ValueError("Duplicate code or code prefix collision.")
        node["character"] = character

    if re.fullmatch(
        r"(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?",
        data,
    ) is None:
        raise ValueError("Invalid Base64 data.")
    try:
        packed = base64.b64decode(data, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid Base64 data.") from exc

    if len(packed) != (bit_length + 7) // 8:
        raise ValueError("Inconsistent packed length.")

    if bit_length == 0:
        if codebook or data:
            raise ValueError("Empty content requires an empty codebook and data.")
        return ""
    if not codebook:
        raise ValueError("Positive bit length requires a codebook.")

    remainder = bit_length % 8
    if remainder and packed[-1] & ((1 << (8 - remainder)) - 1):
        raise ValueError("Nonzero padding bits.")

    result = []
    node = root
    for index in range(bit_length):
        bit = (packed[index // 8] >> (7 - index % 8)) & 1
        if bit not in node:
            raise ValueError("Unknown bit path.")
        node = node[bit]
        if "character" in node:
            result.append(node["character"])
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
        not isinstance(value, str) or not value for value in protected
    ):
        raise ValueError("Protected text must be a tuple of nonempty strings.")

    length = len(prompt)
    fence_mask = bytearray(length)
    fence_character = None
    fence_length = 0
    position = 0

    for line in prompt.splitlines(keepends=True):
        line_end = position + len(line)
        content = line.rstrip("\r\n")
        if fence_character is None:
            opening = re.match(r" {0,3}(`{3,}|~{3,})", content)
            if opening:
                run = opening.group(1)
                fence_character = run[0]
                fence_length = len(run)
                fence_mask[position:line_end] = b"\x01" * len(line)
        else:
            fence_mask[position:line_end] = b"\x01" * len(line)
            closing_pattern = (
                r" {0,3}"
                + re.escape(fence_character)
                + "{"
                + str(fence_length)
                + r",}[ \t]*"
            )
            if re.fullmatch(closing_pattern, content):
                fence_character = None
                fence_length = 0
        position = line_end

    mask = fence_mask[:]
    position = 0
    while position < length:
        if fence_mask[position] or prompt[position] != "`":
            position += 1
            continue

        opening = position
        while position < length and prompt[position] == "`":
            position += 1
        run_length = position - opening
        search = position
        closing_end = None

        while search < length:
            if fence_mask[search] or prompt[search] != "`":
                search += 1
                continue
            run_start = search
            while search < length and prompt[search] == "`":
                search += 1
            if search - run_start == run_length:
                closing_end = search
                break

        if closing_end is None:
            mask[opening:] = b"\x01" * (length - opening)
            break
        mask[opening:closing_end] = b"\x01" * (closing_end - opening)
        position = closing_end

    for literal in protected:
        start = 0
        while True:
            match_start = prompt.find(literal, start)
            if match_start < 0:
                break
            match_end = match_start + len(literal)
            mask[match_start:match_end] = b"\x01" * len(literal)
            start = match_start + 1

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
