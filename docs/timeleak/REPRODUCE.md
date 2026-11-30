# Reproduce TimeLeak 1.1.0

## Offline comparison

Use a fresh directory and CPython 3.13. The verifier and kit use only the Python
standard library. In the delivery archive, run this command from the top-level
directory. From a checkout, pass the same sealed ZIP as `--kit`.

```sh
python -I -S -B docs/timeleak/reproduce_offline.py \
  --kit timeleak-offline-1.1.0.zip --out replay
```

The verifier checks the SHA-256 of the original, sealed kit and the retained
native capture before reading either. It writes `replay/receipt.json` after all
of these results match. Expected recipe digests were predeclared in the kit's
recipe fixtures. Actual digests are computed from newly written files.

| Test | Expected result |
| --- | --- |
| CMP-04, `pipeline` | Run, verify and reproduce `MATCH`. Honest test MSE 100, corrected-feature MSE 0. |
| CMP-04, `temporal` | `MATCH` with a byte-identical report of the literal point and history cases. |
| CMP-04, `pipeline-null` | `MATCH` with zero test-error difference. |
| CMP-05, `valid` | `ADMIT`, exit 0. |
| CMP-05, `unknown-rights` | `HOLD`, exit 2. |
| CMP-05, `unknown-grid` | `HOLD`, exit 2. |
| CMP-05, `reorg-unknown-grid` | `REJECT`, exit 2. The known parent contradiction takes precedence. |
| TimeLeak | All 37 recorded native frames match the pinned synthetic oracle. |

For the browser example, run the following from the delivery root and open
`demo/index.html`. Its point and history results come from the literal fixtures.

```sh
python -I -S -B examples/timeleak/timeleak.py demo --out demo
```

`native-capture.json` records synthetic CLI frames from the rebuilt native
package. Its producer label is metadata. The offline verifier compares those
frames with the independently authored corpus. It starts no native process.

## Fresh native build and capture

Use a dedicated Ubuntu 24.04 x64 environment with a non-root user, Git, Python
3.12, `dpkg-deb`, and the Linux libraries needed by the pinned PostgreSQL packages.
Start with output paths that do not exist. Before running the commands, extract
the delivery into a short, space-free path on the local Linux filesystem, for
example `$HOME/tl`. PostgreSQL's private socket pathname must fit within the
107-byte Linux limit, including the temporary directory and socket filename.
The commands assume the extracted delivery root as the current directory.

1. Check out the exact temporal core commit from the existing repository.

   ```sh
   git clone https://github.com/pouriajamali/point-in-time-reference-lab.git core
   git -C core checkout --detach 72d1225c304fb2bd963a41364fbc90b06c90875a
   git -C core rev-parse HEAD HEAD^{tree}
   ```

   The expected tree is `dd68a522d1136bbe09386deeffbbcf252da0ddf3`.

2. Obtain the Linux x64 SDK `11.0.100` from Microsoft and verify its SHA-512
   against `core/tools/sdk11-normal-inputs.lock.json` before extracting the SDK
   into a project-owned directory. Use a dedicated NuGet configuration and a
   fresh package cache. The pinned dependency and signature controls are in
   `core/tools/ci05/local-managed-inputs05.json`, the three package lock files,
   and `core/vendor/notices/NOTICE-SOURCES.json`. Use a current NuGet audit
   source and required signatures. Set the variables below to absolute paths.

   ```sh
   export DOTNET_ROOT=/path/to/local/dotnet
   export NUGET_CONFIG=/path/to/verified/NuGet.Config
   export NUGET_PACKAGES="$PWD/work-packages"
   export DOTNET_CLI_HOME="$PWD/work-dotnet-home"
   export XDG_RUNTIME_DIR="$PWD/work-runtime"
   mkdir -m 700 "$XDG_RUNTIME_DIR"
   (cd core && "$DOTNET_ROOT/dotnet" --version)
   (cd core && "$DOTNET_ROOT/dotnet" restore src/Reference.Core/Reference.Core.csproj --locked-mode --configfile "$NUGET_CONFIG")
   (cd core && "$DOTNET_ROOT/dotnet" restore src/Reference.Cli/Reference.Cli.csproj --locked-mode --configfile "$NUGET_CONFIG")
   (cd core && "$DOTNET_ROOT/dotnet" restore tests/Reference.Tests/Reference.Tests.csproj --locked-mode --configfile "$NUGET_CONFIG")
   (cd core && "$DOTNET_ROOT/dotnet" run --project tests/Reference.Tests/Reference.Tests.csproj -c Release --no-restore -- -result-xml ../unit.xml)
   python3 -I -S -B core/tools/package.py --rid linux-x64 --local-candidate \
     --commit 72d1225c304fb2bd963a41364fbc90b06c90875a --dotnet "$DOTNET_ROOT/dotnet" \
     --nuget-config "$NUGET_CONFIG" --work "$PWD/build" --out "$PWD/delivery"
   python3 -I -S -B core/tools/extract_package.py \
     --archive delivery/point-in-time-reference-lab-v0.1.0-preview.4-linux-x64.tar.gz --out extracted
   ```

   The unit result should be 51 passed. The packager preserves the dependency
   notices and self-contained Linux binaries. The archive includes timestamped
   SBOM metadata, so freshly built archive bytes may differ from the retained
   candidate. Check the source identity and behavior for the new build.

3. Place the five exact archives from `core/tools/upstream.lock.json` in
   `db-archives`. Use the pinned publisher URLs or previously verified archive
   copies. The tool checks the SHA-256 of every archive before extracting it.
   A missing pinned archive blocks this step.

   ```sh
   python3 -I -S -B core/tools/prepare_linux.py --archives db-archives --out db-fixture
   ref="$PWD/extracted/point-in-time-reference-lab-v0.1.0-preview.4-linux-x64/reference"
   python3 -I -S -B core/tools/check_package.py --package "$(dirname "$ref")" \
     --commit 72d1225c304fb2bd963a41364fbc90b06c90875a --out package-check.json
   python3 -I -S -B core/tools/knowledge_boundary.py --wire-only --cli "$ref" --out wire
   python3 -I -S -B core/tools/integration.py --fixtures db-fixture --cli "$ref" --out integration
   python3 -I -S -B core/tools/knowledge_boundary.py --fixtures db-fixture --cli "$ref" --out knowledge
   python3 -I -S -B examples/timeleak/timeleak.py capture-plan --out plan
   python3 -I -S -B docs/timeleak/capture_live.py --baseline core --kit examples/timeleak \
     --plan plan/capture-plan.json --fixtures db-fixture --cli "$ref" --out live-capture
   ```

   Expected results are 8 package controls, 7 wire cases, 14 integration cases
   with 23 corrections and 1,866 independent point queries, and 37 live-capture
   matches. The history-boundary run expects 17 corrections, 19 historical rows
   and 18 active segments. Keep private process logs and the disposable database
   out of shareable results. Use `live-capture/capture.json` and the comparison
   report to share the synthetic result.

An outside reproducer can report the source and kit digests, environment,
receipt, and first mismatch. Local owner and consumer verification do not provide
that outside receipt.
