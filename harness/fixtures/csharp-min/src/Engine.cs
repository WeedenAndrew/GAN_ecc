namespace Probe;

public static class Engine
{
    public static int Seed(int value)
    {
        return value + 2;
    }

    public static int Caller(int input)
    {
        return Seed(input) * 3;
    }
}
