// Deliberately wrong in one place: it does not lowercase, so exactly one test
// (case-insensitive) fails as BEHAVIOUR. The stub proves the grading, not the code.
Map<String, int> countWords(String text) {
  const punct = '.,!?;:"\'()';
  final counts = <String, int>{};
  for (final raw in text.split(RegExp(r'\s+'))) {
    var start = 0, end = raw.length;
    while (start < end && punct.contains(raw[start])) start++;
    while (end > start && punct.contains(raw[end - 1])) end--;
    final word = raw.substring(start, end);
    if (word.isEmpty) continue;
    counts[word] = (counts[word] ?? 0) + 1;
  }
  return counts;
}
