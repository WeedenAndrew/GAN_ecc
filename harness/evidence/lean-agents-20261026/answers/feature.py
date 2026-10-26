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
            node, code = pending.pop()
            if isinstance(node, str):
                codebook[node] = code or "0"
            else:
                left, right = node
                pending.append((right, code + "1"))
                pending.append((left, code + "0"))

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
            if "character" in node:
                raise ValueError("Codebook contains a prefix collision.")
            node = node.setdefault(bit, {})
        if node:
            raise ValueError("Codebook contains duplicate or conflicting codes.")
        node["character"] = character

    try:
        encoded_data = data.encode("ascii")
        raw = base64.b64decode(encoded_data, validate=True)
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise ValueError("Invalid Base64 data.") from exc

    if base64.b64encode(raw).decode("ascii") != data:
        raise ValueError("Invalid Base64 representation.")
    if len(raw) != (bit_length + 7) // 8:
        raise ValueError("Packed byte length does not match bit length.")

    if bit_length == 0:
        if codebook or data:
            raise ValueError("An empty packet requires empty codebook and data.")
        return ""
    if not codebook:
        raise ValueError("Positive bit length requires a codebook.")

    remainder = bit_length % 8
    if remainder and raw[-1] & ((1 << (8 - remainder)) - 1):
        raise ValueError("Padding bits must be zero.")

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


def _code_protection(prompt: str) -> bytearray:
    protected = bytearray(len(prompt))
    fence_character = None
    fence_length = 0
    offset = 0

    for line in prompt.splitlines(keepends=True):
        end = offset + len(line)
        body = line
        if body.endswith("\n"):
            body = body[:-1]
            if body.endswith("\r"):
                body = body[:-1]
        elif body.endswith("\r"):
            body = body[:-1]

        if fence_character is not None:
            protected[offset:end] = b"\x01" * (end - offset)
            closing = re.fullmatch(r" {0,3}(`+|~+)[ \t]*", body)
            if closing:
                run = closing.group(1)
                if run[0] == fence_character and len(run) >= fence_length:
                    fence_character = None
                    fence_length = 0
        else:
            opening = re.match(r" {0,3}(`{3,}|~{3,})", body)
            if opening:
                run = opening.group(1)
                fence_character = run[0]
                fence_length = len(run)
                protected[offset:end] = b"\x01" * (end - offset)
        offset = end

    index = 0
    while index < len(prompt):
        if protected[index] or prompt[index] != "`":
            index += 1
            continue

        opening = index
        while index < len(prompt) and prompt[index] == "`" and not protected[index]:
            index += 1
        run_length = index - opening
        search = index
        closing_end = None

        while search < len(prompt):
            if protected[search]:
                search += 1
                continue
            if prompt[search] != "`":
                search += 1
                continue
            run_start = search
            while (
                search < len(prompt)
                and prompt[search] == "`"
                and not protected[search]
            ):
                search += 1
            if search - run_start == run_length:
                closing_end = search
                break

        if closing_end is None:
            protected[opening:] = b"\x01" * (len(prompt) - opening)
            break
        protected[opening:closing_end] = b"\x01" * (closing_end - opening)
        index = closing_end

    return protected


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

    protection = _code_protection(prompt)
    for literal in protected:
        start = 0
        while True:
            found = prompt.find(literal, start)
            if found == -1:
                break
            end = found + len(literal)
            protection[found:end] = b"\x01" * len(literal)
            start = found + 1

    replacements = {
        "in order to": "to",
        "due to the fact that": "because",
        "for the purpose of": "for",
    }
    pattern = re.compile(
        r"\b(?:in order to|due to the fact that|for the purpose of)\b"
    )
    pieces = []
    previous = 0
    for match in pattern.finditer(prompt):
        start, end = match.span()
        if any(protection[start:end]):
            continue
        pieces.append(prompt[previous:start])
        pieces.append(replacements[match.group()])
        previous = end
    pieces.append(prompt[previous:])
    candidate = "".join(pieces)

    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
