namespace Probe.Tests;

[TestClass]
public class PassTest
{
    [TestMethod]
    public void CallerTriplesSeed()
    {
        Assert.AreEqual(9, Probe.Engine.Caller(1));
    }
}
