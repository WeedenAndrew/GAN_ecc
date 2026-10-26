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
            node, code = stack.pop()
            if isinstance(node, str):
                codebook[node] = code or "0"
            else:
                left, right = node
                stack.append((right, code + "1"))
                stack.append((left, code + "0"))

    packed = bytearray()
    accumulator = 0
    pending = 0
    bit_length = 0
    for character in prompt:
        code = codebook[character]
        bit_length += len(code)
        for bit in code:
            accumulator = (accumulator << 1) | (bit == "1")
            pending += 1
            if pending == 8:
                packed.append(accumulator)
                accumulator = 0
                pending = 0

    if pending:
        packed.append(accumulator << (8 - pending))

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
            if "" in node:
                raise ValueError("Conflicting codes.")
            node = node.setdefault(bit, {})
        if node:
            raise ValueError("Conflicting codes.")
        node[""] = character

    if bit_length == 0:
        if codebook or data:
            raise ValueError("Empty input requires an empty codebook and data.")
        return ""
    if not codebook:
        raise ValueError("Positive bit length requires a codebook.")

    try:
        packed = base64.b64decode(data.encode("ascii"), validate=True)
    except (ValueError, binascii.Error) as error:
        raise ValueError("Invalid Base64 data.") from error

    if len(packed) != (bit_length + 7) // 8:
        raise ValueError("Packed data length does not match bit length.")

    remainder = bit_length % 8
    if remainder and packed[-1] & ((1 << (8 - remainder)) - 1):
        raise ValueError("Nonzero padding bits.")

    characters = []
    node = root
    for index in range(bit_length):
        bit = "1" if packed[index // 8] & (1 << (7 - index % 8)) else "0"
        if bit not in node:
            raise ValueError("Unknown bit path.")
        node = node[bit]
        if "" in node:
            characters.append(node[""])
            node = root

    if node is not root:
        raise ValueError("Incomplete final code.")

    return "".join(characters)


def _fenced_ranges(prompt: str) -> list[tuple[int, int]]:
    ranges = []
    opening_start = None
    opening_character = None
    opening_length = 0

    for match in re.finditer(r"[^\n]*(?:\n|$)", prompt):
        line = match.group()
        if not line:
            continue
        if line.endswith("\n"):
            line = line[:-1]
        if line.endswith("\r"):
            line = line[:-1]

        if opening_start is None:
            opening = re.match(r" {0,3}(`{3,}|~{3,})", line)
            if opening:
                run = opening.group(1)
                opening_start = match.start()
                opening_character = run[0]
                opening_length = len(run)
        else:
            closing = re.fullmatch(r" {0,3}(`+|~+)[ \t]*", line)
            if closing:
                run = closing.group(1)
                if run[0] == opening_character and len(run) >= opening_length:
                    ranges.append((opening_start, match.end()))
                    opening_start = None

    if opening_start is not None:
        ranges.append((opening_start, len(prompt)))
    return ranges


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
        raise ValueError("Protected must be a tuple of nonempty strings.")

    mask = bytearray(len(prompt))
    fences = _fenced_ranges(prompt)

    def protect(start, end):
        mask[start:end] = b"\x01" * (end - start)

    for start, end in fences:
        protect(start, end)

    segments = []
    previous_end = 0
    for start, end in fences:
        segments.append((previous_end, start))
        previous_end = end
    segments.append((previous_end, len(prompt)))

    unmatched = False
    for start, end in segments:
        runs = list(re.finditer(r"`+", prompt, pos=start, endpos=end)) if False else list(
            re.compile(r"`+").finditer(prompt, start, end)
        )
        index = 0
        while index < len(runs):
            opening = runs[index]
            closing_index = index + 1
            while (
                closing_index < len(runs)
                and len(runs[closing_index].group()) != len(opening.group())
            ):
                closing_index += 1

            if closing_index == len(runs):
                protect(opening.start(), len(prompt))
                unmatched = True
                break

            protect(opening.start(), runs[closing_index].end())
            index = closing_index + 1
        if unmatched:
            break

    for literal in protected:
        start = prompt.find(literal)
        while start != -1:
            protect(start, start + len(literal))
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
        if not any(mask[match.start():match.end()]):
            pieces.append(prompt[previous_end:match.start()])
            pieces.append(replacements[match.group()])
            previous_end = match.end()
    pieces.append(prompt[previous_end:])
    candidate = "".join(pieces)

    result = compare_prompt_tokens(prompt, candidate, count_tokens)
    result["candidate"] = candidate
    return result
