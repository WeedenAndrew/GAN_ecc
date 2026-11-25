# research/split.awk — cut one source into sections. Nothing is truncated.
#
#   awk -f split.awk -v F=<file number> -v D=<out dir> -v CAP=<max chars> \
#       -v MD=<1 markdown | 0 other> -v LABEL=<path as written> <file>
#
# Markdown is cut at '#' and '##' headings (not inside ``` or ~~~ fences).
# A section over CAP characters is cut again at line boundaries into parts
# F<F>.S<n>.1, .2, ... Other files are cut by size only. Each section is
# written to D/<id>, and one row per section is appended to D/catalog.tsv:
#   id <TAB> label <TAB> heading <TAB> chars <TAB> first line
# Joining the section files in catalog order gives back the whole file.

function emit(id, head, from, to,    j, out, c, first) {
  out = D "/" id; c = 0; first = ""
  printf "" > out
  for (j = from; j <= to; j++) {
    print L[j] > out; c += length(L[j]) + 1
    if (first == "" && L[j] ~ /[^[:space:]]/ && L[j] !~ /^#+ /) first = L[j]
  }
  close(out)
  # run.sh runs this under LC_ALL=C, so lengths are bytes: when the cut lands inside
  # a UTF-8 character, drop that partial character (codex refuses invalid UTF-8).
  if (length(first) > 100) { first = substr(first, 1, 100); sub(/[\300-\377][\200-\277]*$/, "", first) }
  gsub(/[\t|]/, " ", first); gsub(/[\t|]/, " ", head)
  printf "%s\t%s\t%s\t%d\t%s\n", id, LABEL, head, c, first >> (D "/catalog.tsv")
  close(D "/catalog.tsv")
}
function flush(    j, w, tot, nb, n, start, c, k, base) {
  if (nl == 0) return
  tot = 0; nb = 0
  for (j = 1; j <= nl; j++) { tot += length(L[j]) + 1; if (L[j] ~ /[^[:space:]]/) nb = 1 }
  if (!nb && s == 0) { nl = 0; return }      # blank lines before the first heading
  s++; base = "F" F ".S" s
  if (tot <= CAP) emit(base, H, 1, nl)
  else {
    n = 0; start = 1; c = 0
    for (j = 1; j <= nl; j++) {
      w = length(L[j]) + 1
      if (c > 0 && c + w > CAP) { n++; ps[n] = start; pe[n] = j - 1; start = j; c = 0 }
      c += w
    }
    n++; ps[n] = start; pe[n] = nl
    for (k = 1; k <= n; k++) emit(base "." k, H " (part " k "/" n ")", ps[k], pe[k])
  }
  nl = 0
}
BEGIN { s = 0; nl = 0; fence = 0; H = MD ? "(before the first heading)" : "(whole file)" }
{ sub(/\r$/, "") }
MD && /^[[:space:]]*(```|~~~)/ { fence = !fence }
MD && !fence && /^##? / { flush(); H = $0; sub(/^#+ +/, "", H) }
{ L[++nl] = $0 }
END { flush() }
