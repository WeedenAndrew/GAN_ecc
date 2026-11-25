# Fetch trial 1: can the research workers read JSON, CSV and raw files through the Fetch tool?

tool: fetch

Andrew, 2026-11-18 00:51: "it is installed and ready for its test run". This is a smoke test of the MCP Fetch tool, which the workers have in this run and the built-in web tool's earlier failures on JSON and CSV pages are why. Use at most two workers. Keep answers short: facts and the tool report, nothing else.

**Hard limit:** fetch only the three URLs below, and nothing else. Open, download or compute no market data or data series of any kind.

1. **JSON.** From `https://pypi.org/pypi/mcp-server-fetch/json`: the values of `info.requires_python` and `info.license`, and the five newest version numbers under `releases`. First try the built-in web tool on that URL and report exactly what it returned, then use `fetch` (with `raw=true`).
2. **CSV.** From `https://www.iana.org/assignments/media-types/application.csv`: the full rows for `json` and `pdf` (their Name, Template and Reference columns). Use `fetch` with `raw=true`.
3. **Raw file and paging.** From `https://raw.githubusercontent.com/modelcontextprotocol/servers/main/src/fetch/README.md` with `raw=true`: every command-line flag the server documents. Then fetch it again with `start_index=5000` and quote the first heading on that second page.
4. **Tool report.** For each URL: the tool used, whether it worked, about how many characters came back, and how many `fetch` calls it took. Say plainly if `fetch` was unavailable, was refused, or errored, with the exact message.

Out of scope: trading, markets, prices; installing or running anything.
