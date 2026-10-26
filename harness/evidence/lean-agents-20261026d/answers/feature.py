from collections import Counter
from collections.abc import Callable
import base64
import binascii
import heapq
import json
import re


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
        pending = [(heap[0][2], "")]
        while pending:
            node, prefix = pending.pop()
            if isinstance(node, str):
                codebook[node] = prefix or "0"
            else:
                left, right = node
                pending.append((right, prefix + "1"))
                pending.append((left, prefix + "0"))

    packed = bytearray()
    accumulator = 0
    buffered_bits = 0
    bit_length = 0
    for character in prompt:
        code = codebook[character]
        bit_length += len(code)
        for bit in code:
            accumulator = (accumulator << 1) | (bit == "1")
            buffered_bits += 1
            if buffered_bits == 8:
                packed.append(accumulator)
                accumulator = 0
                buffered_bits = 0

    if buffered_bits:
        packed.append(accumulator << (8 - buffered_bits))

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
            if None in node:
                raise ValueError("Conflicting codes.")
            node = node.setdefault(bit, {})
        if node:
            raise ValueError("Conflicting codes.")
        node[None] = character

    if bit_length == 0:
        if codebook or data:
            raise ValueError("Empty input requires an empty codebook and data.")
        return ""

    if not codebook:
        raise ValueError("Positive bit length requires a codebook.")

    try:
        packed = base64.b64decode(data, validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError("Invalid Base64 data.") from error

    if len(packed) != (bit_length + 7) // 8:
        raise ValueError("Packed byte length does not match bit length.")

    remainder = bit_length % 8
    if remainder and packed[-1] & ((1 << (8 - remainder)) - 1):
        raise ValueError("Nonzero trailing padding bits.")

    characters = []
    node = root
    for index in range(bit_length):
        bit = "1" if packed[index // 8] & (1 << (7 - index % 8)) else "0"
        if bit not in node:
            raise ValueError("Unknown bit path.")
        node = node[bit]
        if None in node:
            characters.append(node[None])
            node = root

    if node is not root:
        raise ValueError("Incomplete final code.")

    return "".join(characters)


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
    fenced = bytearray(length)
    fence_character = None
    fence_length = 0
    offset = 0

    for line in prompt.splitlines(keepends=True):
        content = line.rstrip("\r\n")
        if fence_character is None:
            opening = re.match(r" {0,3}(`{3,}|~{3,})", content)
            if opening:
                run = opening.group(1)
                fence_character = run[0]
                fence_length = len(run)
                fenced[offset:offset + len(line)] = b"\x01" * len(line)
        else:
            fenced[offset:offset + len(line)] = b"\x01" * len(line)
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
        offset += len(line)

    mask = bytearray(fenced)
    runs = [
        match
        for match in re.finditer(r"`+", prompt)
        if not any(fenced[match.start():match.end()])
    ]
    run_index = 0
    while run_index < len(runs):
        opening = runs[run_index]
        closing_index = run_index + 1
        while closing_index < len(runs):
            if len(runs[closing_index].group()) == len(opening.group()):
                break
            closing_index += 1

        if closing_index == len(runs):
            mask[opening.start():] = b"\x01" * (length - opening.start())
            break

        end = runs[closing_index].end()
        mask[opening.start():end] = b"\x01" * (end - opening.start())
        run_index = closing_index + 1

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
    previous = 0
    for match in pattern.finditer(prompt):
        if not any(mask[match.start():match.end()]):
            pieces.append(prompt[previous:match.start()])
            pieces.append(replacements[match.group()])
            previous = match.end()
    pieces.append(prompt[previous:])
    candidate = "".join(pieces)

    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
