# csharp-min: the C# adapter's probe fixture

The smallest project for the C# adapter (plan item 5): one MSTest project (`dotnet new mstest`
template from .NET SDK 10.0.404, MSTest 4.0.2) with `src/Engine.cs` (seed `Seed`, caller
`Caller`) and one passing and one deliberately failing test file. The adapter's `probe.json`
carries these same files. The SDK exists only inside the gan-lab WSL VM (`~/.dotnet`); Windows
has the .NET 6 runtime and no SDK, and nothing was installed on Windows.
