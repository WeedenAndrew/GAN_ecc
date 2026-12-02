public static class Feature
{
    private static readonly char[] Punctuation = ".,!?;:\"'()".ToCharArray();

    // Deliberately leaves case unchanged so the stub exercises a behaviour failure.
    public static Dictionary<string, int> CountWords(string text)
    {
        var counts = new Dictionary<string, int>();
        foreach (var raw in text.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries))
        {
            var word = raw.Trim(Punctuation);
            if (word.Length > 0)
            {
                counts[word] = counts.GetValueOrDefault(word) + 1;
            }
        }
        return counts;
    }
}
