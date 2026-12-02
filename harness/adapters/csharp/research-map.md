# C# adapter evidence ledger

Compiled 2026-12-01 by the language-adapter-universal job from the docs_provider (provider `cached_fetch`; Context7 is not configured on this machine) and from commands run inside the isolated gan-lab WSL VM. Windows has only the .NET 6 runtime and NO SDK; nothing may be installed on Windows. The .NET SDK 10.0.404 is installed user-locally in gan-lab at `$HOME/.dotnet` (no sudo there). gan-lab has drive automount and interop OFF: the VM cannot see Windows files, so the adapter must send the project into the VM itself.

- [dotnet build](https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-build) and [C# compiler messages](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/): verified in gan-lab with `dotnet build -nologo -v q -clp:NoSummary`. Each diagnostic is one line `ABSOLUTE_PATH(LINE,COL): error CSNNNN: MESSAGE [ABSOLUTE_PROJECT.csproj]` (or `warning CSNNNN`); exit code 1 on errors, 0 when only warnings. Lines may repeat; deduplicate. A broken seed gave `/home/gan/work/.../src/Engine.cs(4,56): error CS1525: Invalid expression term ';' [...]`. Map paths back to POSIX project-relative names by stripping the VM project directory. Only `error` lines are compilation errors; blame `tester` for files under `tests/`, else `builder`; kind CONTRACT; message prefixed `CSharpCompileError (blame): `. Analyzer-only warnings (for example `MSTEST0001`, prefixed `CSC :` with no file) are not errors. compile and check both build the whole project; `files` only filters which diagnostics are returned when given.
- [Unreachable code CS0162 and unused variable CS0219](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/compiler-messages/cs0162): verified: an unused local and a statement after `return` give `warning CS0219: The variable 'unused' is assigned but its value is never used` at (6,13) and `warning CS0162: Unreachable code detected` at (8,9), and the build still succeeds. dead maps CS0162 to code UNREACHABLE and CS0219/CS0168 to UNUSED_VARIABLE, returns diagnostics with file/line/code/message, and never edits the source when apply is false (apply true may refuse by returning removed 0).
- [dotnet test](https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-test): verified `dotnet test --filter "FullyQualifiedName~Probe.Tests.FailTest" --logger "trx;LogFileName=r.trx" --results-directory DIR` runs one test class (VSTest mode, MSTest 4.0.2) and writes TRX. TRX namespace `http://microsoft.com/schemas/VisualStudio/TeamTest/2010`; each `UnitTestResult` has `testName`, `testId`, `outcome` (Passed/Failed/NotExecuted) and for failures `Output/ErrorInfo/Message` (for example `Assert.AreEqual failed. Expected:<99>. Actual:<3>. ...`) and `StackTrace`. `TestDefinitions/UnitTest` (attribute `id` equals the result's `testId`) has child `TestMethod` with `className`. dotnet test exits 1 when a test fails, still writing TRX. Convert TRX to JUnit XML with ElementTree: testsuite/testcase(classname,name); Passed -> no child; Failed -> `failure message=...`; NotExecuted -> skipped. A build failure or a missing/empty TRX means no test ran: emit a testcase with an `error` element (CONTRACT), never a pass. Test ids are project-relative test FILE paths (for example `tests/FailTest.cs`): read the file, find `namespace X;` (file-scoped) and `public class Y`, and filter `FullyQualifiedName~X.Y` (join several ids with `|`). Write the JUnit to the requested absolute report path and return the same UTF-8 string as `junit`, with counts.
- [dotnet new mstest template](https://learn.microsoft.com/en-us/dotnet/core/testing/unit-testing-csharp-with-mstest): verified `dotnet new mstest` (SDK 10.0.404) produces an SDK-style csproj with TargetFramework net10.0, LangVersion latest, ImplicitUsings and Nullable enable, `PackageReference Include="MSTest" Version="4.0.2"` and a global `Using Include="Microsoft.VisualStudio.TestTools.UnitTesting"`. Package restore downloads into gan-lab's NuGet cache (network works inside gan-lab). setup runs `dotnet restore` in the VM copy (project-local `obj/`) and returns argv and output; detect is true when the project directory has a `*.csproj` at its top level, false for an empty or missing directory (no VM call needed).
- [C# methods](https://learn.microsoft.com/en-us/dotnet/csharp/programming-guide/classes-and-structs/methods) and [bool literals](https://learn.microsoft.com/en-us/dotnet/csharp/language-reference/builtin-types/bool): slice, seams, literals and mutants need no SDK and run in Python on Windows. Scan source lexically (mask strings, chars and comments; balanced braces). A method declaration is a line like `public static int Seed(int value)` followed by a brace body; its span is from the declaration line to the closing brace line, inclusive, 1-based. Calls: an identifier followed by `(` inside another method's body, resolved only to a uniquely named method in the project's non-test sources; ambiguous or unknown names are left out. rings=0 returns only the seed spans; rings=1 adds direct callers and callees. Signatures keep only the declaration head (for example `public static int Seed(int value)`): no braces, no `=>`, no `;`, no `=`, no quotes. Seams entries have exactly file, symbol, signature, changed (true for requested seeds), calls; call rows exactly file, caller, callee, line; include the seed and every known caller. Symbols are bare method names. literals: `true`/`false`/`null` map to True/False/None; core error names are .NET exceptions such as ArgumentException, ArgumentNullException, ArgumentOutOfRangeException, InvalidOperationException, NotSupportedException, NullReferenceException, IndexOutOfRangeException, DivideByZeroException, FormatException, KeyNotFoundException. mutants: deterministic rule-based edits of integer literals and `+`/`-`/`*` operators inside method bodies (never in strings/comments), each a full changed source with a `what` description, at most `limit`.
- Bridge to gan-lab (local design, verified with tar over stdin): build a tar of the project in Python with `tarfile` (exclude `bin/`, `obj/`, `.gan-*`), and run `subprocess.run(["wsl.exe", "-d", "gan-lab", "--exec", "bash", "-lc", SCRIPT], input=TAR_BYTES, capture_output=True, timeout=900)` with no Windows shell. SCRIPT: `export PATH="$HOME/.dotnet:$PATH" DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1; d="$HOME/work/gan-csharp/KEY"; mkdir -p "$d" && cd "$d" && find . -mindepth 1 -maxdepth 1 ! -name bin ! -name obj -exec rm -rf {} + && tar -xf - && COMMAND`, where KEY is the first 16 hex of sha256 of the absolute Windows project path, so `obj/` restore state persists between calls. Print the TRX after a unique marker line so stdout carries both the dotnet output and the file. Decode output as UTF-8 with errors replaced. If `wsl.exe` is missing or `$HOME/.dotnet/dotnet` does not exist, raise RuntimeError (fail closed). Never install anything from the adapter.
- Fixture: use exactly the files of `harness/fixtures/csharp-min` (below) in probe.json. Spans: seed `src/Engine.cs` `Seed` lines 5-8; caller `src/Engine.cs` `Caller` lines 10-13. pass_test `tests/PassTest.cs`, fail_test `tests/FailTest.cs`. compile_error is `namespace Probe;\npublic static class Engine\n{\n    public static int Seed(int value) { return value + ; }\n    public static int Caller(int input) { return Seed(input) * 3; }\n}\n`. dead_source is `namespace Probe;\n\npublic static class Engine\n{\n    public static int Seed(int value)\n    {\n        int unused = 3;\n        return value + 2;\n        value = value + 1;\n    }\n\n    public static int Caller(int input)\n    {\n        return Seed(input) * 3;\n    }\n}\n`. literal_words: true/false/null -> True/False/None. The seed `return value + 2;` yields compiling mutants (2 -> 3, 2 -> 1, + -> -).
- Toolchain table for adapter.toml: `[toolchain]` tool "dotnet", version "10.0", check ["wsl.exe", "-d", "gan-lab", "--exec", "bash", "-lc", "$HOME/.dotnet/dotnet --version"], cache_dir "obj", env {}, and `[toolchain.install]` with only `gan-lab = ["bash", "-lc", "curl -sSL https://dot.net/v1/dotnet-install.sh -o $HOME/dotnet-install.sh && bash $HOME/dotnet-install.sh --channel 10.0 --install-dir $HOME/.dotnet --no-path"]` ([dotnet-install scripts](https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-install-script)). The writer may not add status or signature.

## Fixture files (harness/fixtures/csharp-min)

### Probe.csproj
~~~
<Project Sdk="Microsoft.NET.Sdk">

  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <LangVersion>latest</LangVersion>
    <ImplicitUsings>enable</ImplicitUsings>
    <Nullable>enable</Nullable>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="MSTest" Version="4.0.2" />
  </ItemGroup>

  <ItemGroup>
    <Using Include="Microsoft.VisualStudio.TestTools.UnitTesting" />
  </ItemGroup>

</Project>
~~~

### MSTestSettings.cs
~~~
[assembly: Parallelize(Scope = ExecutionScope.MethodLevel)]
~~~

### src/Engine.cs
~~~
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
~~~

### tests/PassTest.cs
~~~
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
~~~

### tests/FailTest.cs
~~~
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
~~~
