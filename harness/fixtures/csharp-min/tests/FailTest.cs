namespace Probe.Tests;

[TestClass]
public class FailTest
{
    [TestMethod]
    public void SeedDeliberatelyFails()
    {
        Assert.AreEqual(99, Probe.Engine.Seed(1));
    }
}
