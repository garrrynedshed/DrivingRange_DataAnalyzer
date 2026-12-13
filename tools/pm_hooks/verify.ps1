param([string]$Package = "$PSScriptRoot/../../.codex/delivery-hooks/cc0dfb558ce46f29")
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path "$PSScriptRoot/../..").Path
$evidence = Join-Path $root 'build-evidence/pm-hooks'
New-Item -ItemType Directory -Force -Path $evidence | Out-Null
$previous = $env:PM_PACKAGE
function Get-DrivingRangeHookInputs {
    $files = Get-ChildItem -Recurse -File -LiteralPath @(
        "$root/AGENTS.md", "$root/CLAUDE.md", "$root/.claude", "$root/.codex",
        "$root/dashboard", "$root/board", "$root/project", "$root/tools/pm_hooks"
    )
    $files += Get-ChildItem -File -Path "$Package/*.cjs","$Package/*.json"
    $files | Sort-Object FullName | Get-FileHash | ForEach-Object { "$($_.Hash)  $($_.Path)" }
}
try {
    $env:PM_PACKAGE = (Resolve-Path -LiteralPath $Package).Path
    $before = Get-DrivingRangeHookInputs
    $before | Set-Content "$evidence/inputs.txt"
    $tests = @("$Package/test.cjs") + @(Get-ChildItem -Path "$PSScriptRoot/*.test.cjs" | ForEach-Object FullName)
    node --test --test-reporter=spec @tests | Tee-Object -FilePath "$evidence/tests.txt"
    if ($LASTEXITCODE -ne 0) { throw 'Hook tests failed' }
    $changes = Compare-Object $before (Get-DrivingRangeHookInputs)
    if ($changes) { $changes | Format-List; throw 'Inputs changed during the test, rerun verification' }
    'Shared code, local configuration and live records unchanged during tests.' |
        Tee-Object -FilePath "$evidence/tests.txt" -Append
} finally {
    $env:PM_PACKAGE = $previous
}
