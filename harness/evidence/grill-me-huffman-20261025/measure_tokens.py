"""measure_tokens.py — R1 with a real tokenizer: does the Huffman packet save tokens?

Uses OpenAI's o200k_base tokenizer (tiktoken), the family the builder's model
uses. Claude's tokenizer is not available locally, so this says nothing exact
about Claude's counts. The module is read from the gan branch, so this works
before or after the merge.

    C:\\Python313\\python.exe -m venv %TEMP%\\tok-venv
    %TEMP%\\tok-venv\\Scripts\\python.exe -m pip install -q tiktoken
    %TEMP%\\tok-venv\\Scripts\\python.exe harness\\evidence\\grill-me-huffman-20261025\\measure_tokens.py [file ...]

With no file, it measures the Grill-Me handoff prompt in the vault.
"""
import subprocess
import sys
import types
from pathlib import Path

import tiktoken

REPO = Path(__file__).resolve().parents[3]
BRANCH = "gan/GAN_ecc-20261025-053236"
DEFAULT = Path(r"C:\Users\andre\Desktop\projects\~~vaults~~\engineering_Journal\Artifacts\Grill-Me"
               r"\handoff-chatgpt-2026-10-25.md")

src = subprocess.run(["git", "-C", str(REPO), "show", f"{BRANCH}:harness/huffman_prompt.py"],
                     capture_output=True, text=True, encoding="utf-8", check=True).stdout
H = types.ModuleType("huffman_prompt")
exec(compile(src, "huffman_prompt.py", "exec"), H.__dict__)

enc = tiktoken.get_encoding("o200k_base")
count = lambda s: len(enc.encode(s))

for path in [Path(p) for p in sys.argv[1:]] or [DEFAULT]:
    text = path.read_text(encoding="utf-8")
    packet = H.huffman_encode(text)
    assert H.huffman_decode(packet) == text, "round trip failed"
    r = H.compare_prompt_tokens(text, packet, count)
    change = r["candidate_tokens"] - r["original_tokens"]
    print(f"{path.name}: {len(text)} characters")
    print(f"  original prompt   {r['original_tokens']:>7} tokens")
    print(f"  Huffman packet    {r['candidate_tokens']:>7} tokens  ({change:+d}, "
          f"{change / max(r['original_tokens'], 1):+.0%})")
    print(f"  kept: {'the packet' if r['prompt'] == packet and packet != text else 'the original'}; "
          f"saved {r['saved_tokens']} tokens")
