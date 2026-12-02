[TestClass]
public class FeatureTests
{
    [TestMethod]
    public void EmptyStringGivesAnEmptyMap() =>
        Check("", [], "empty strings give empty maps");

    [TestMethod]
    public void RepeatsAreCounted() =>
        Check("a a a", ["a=3"], "repeated words are counted");

    [TestMethod]
    public void CaseInsensitive() =>
        Check("The the THE", ["the=3"], "word counts ignore case");

    [TestMethod]
    public void PunctuationIsStripped() =>
        Check("hello, world! hello.", ["hello=2", "world=1"], "punctuation is stripped from word boundaries");

    [TestMethod]
    public void PunctuationAloneIsSkipped() =>
        Check("...", [], "punctuation alone is skipped");

    private static void Check(string text, string[] expected, string message)
    {
        var entries = Feature.CountWords(text).Select(pair => $"{pair.Key}={pair.Value}").ToArray();
        CollectionAssert.AreEquivalent(expected, entries, message);
    }
}
