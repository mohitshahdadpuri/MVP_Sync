<#
.SYNOPSIS
  Runs the mvpsync phone E2E checks on an Android phone over adb.

.DESCRIPTION
  Installs three builds of demo-apps/phone-cases (before, bumped, fixed), opens
  each check's screen, presses Back or Home where the check needs it, reads the
  result the app writes to logcat, takes screenshots and writes a report.

  What it does on the phone:
    - installs and, at the end, uninstalls com.example.phonecases
    - grants that app READ_CONTACTS (it only checks a column name, no contact is read)
    - presses Back and Home, and rotates only its own cutout screen to landscape
    - writes one screenshot at a time to /data/local/tmp and deletes it after pulling
  It changes no phone setting and clears no logs.

  Works in Windows PowerShell 5.1 and PowerShell 7 (also on Linux, as in CI).

.EXAMPLE
  .\run-phone-e2e.ps1 -ApkDir C:\Downloads\phone-e2e-apks

.EXAMPLE
  .\run-phone-e2e.ps1 -Build      # builds the three APKs first (needs Python, mvpsync and Gradle)
#>
[CmdletBinding()]
param(
    # Folder with before.apk, bumped.apk and fixed.apk (the phone-e2e-apks CI artifact).
    [string]$ApkDir = "",
    # Where the report and screenshots go.
    [string]$OutDir = "",
    # adb serial, needed when more than one device is connected.
    [string]$Serial = "",
    [string]$Adb = "adb",
    [string[]]$Variants = @("before", "bumped", "fixed"),
    # Run only these case ids, such as PB-001,NET-001.
    [string[]]$Cases = @(),
    # Build the APKs from demo-apps/phone-cases before running.
    [switch]$Build,
    [string]$Python = "python",
    [string]$Gradle = "gradle",
    [int]$TargetSdk = 37,
    [int]$BaseSdk = 35,
    # Don't wait for Enter before starting (for CI).
    [switch]$NoPrompt,
    # Leave the demo app installed afterwards.
    [switch]$KeepApp,
    # Exit with code 1 when a check doesn't behave as its recipe says.
    [switch]$FailOnMismatch
)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$spec = Get-Content -Raw -Encoding UTF8 (Join-Path $PSScriptRoot "cases.json") | ConvertFrom-Json
$pkg = $spec.package
$tag = $spec.tag
if (-not $OutDir) { $OutDir = Join-Path (Get-Location) ("phone-e2e-" + (Get-Date -Format "yyyyMMdd-HHmmss")) }
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path
$serialArgs = @()
if ($Serial) { $serialArgs = @("-s", $Serial) }

function Invoke-Adb {
    param([string[]]$AdbArgs, [switch]$AllowFail)
    $ErrorActionPreference = "Continue"
    $out = & $Adb @serialArgs @AdbArgs 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    if ($code -ne 0 -and -not $AllowFail) {
        throw "adb $($AdbArgs -join ' ') failed with code ${code}: $($out -join ' ')"
    }
    return , @($out)
}

function Invoke-Tool {
    param([string]$Exe, [string[]]$ToolArgs, [string]$Log)
    $ErrorActionPreference = "Continue"
    & $Exe @ToolArgs *>&1 | ForEach-Object { "$_" } | Out-File -Append -Encoding utf8 $Log
    if ($LASTEXITCODE -ne 0) { throw "$Exe $($ToolArgs -join ' ') failed. See $Log" }
}

# ---------------------------------------------------------------- build (optional)
if ($Build) {
    $src = Join-Path $repo "demo-apps/phone-cases"
    $work = Join-Path $OutDir "work"
    $ApkDir = Join-Path $OutDir "apks"
    New-Item -ItemType Directory -Force -Path $work, $ApkDir | Out-Null
    $log = Join-Path $OutDir "build.log"
    foreach ($v in $Variants) {
        $dir = Join-Path $work $v
        if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
        Copy-Item -Recurse $src $dir
        if ($v -eq "bumped") {
            Invoke-Tool $Python @("-m", "mvpsync", "fix", $dir, "--only", "SDK-001,SDK-002", "--target-sdk", "$TargetSdk") $log
        } elseif ($v -eq "fixed") {
            Invoke-Tool $Python @("-m", "mvpsync", "fix", $dir, "--target-sdk", "$TargetSdk") $log
        }
        Write-Host "Building $v ..."
        Invoke-Tool $Gradle @("-p", $dir, "--no-daemon", "--console=plain", "assembleDebug") $log
        Copy-Item (Join-Path $dir "app/build/outputs/apk/debug/app-debug.apk") (Join-Path $ApkDir "$v.apk")
    }
}
if (-not $ApkDir) { $ApkDir = Join-Path $PSScriptRoot "apks" }
foreach ($v in $Variants) {
    if (-not (Test-Path (Join-Path $ApkDir "$v.apk"))) {
        throw "Missing $v.apk in $ApkDir. Download the phone-e2e-apks artifact from the phone-e2e workflow, or run with -Build."
    }
}

# ---------------------------------------------------------------- device
$state = (Invoke-Adb @("get-state") -AllowFail) -join " "
if ($state -notmatch "device") {
    throw "No phone found by adb ($state). Connect it with USB debugging on, or pass -Serial when more than one is connected."
}
$api = [int]((Invoke-Adb @("shell", "getprop", "ro.build.version.sdk"))[0].Trim())
$release = (Invoke-Adb @("shell", "getprop", "ro.build.version.release"))[0].Trim()
$model = (Invoke-Adb @("shell", "getprop", "ro.product.model"))[0].Trim()
Write-Host "Device: $model, Android $release (API $api)"
if ($api -lt $TargetSdk) {
    Write-Warning "This phone runs API $api. Checks for API $TargetSdk changes will show as needing a newer Android."
}
if (-not $NoPrompt) {
    Read-Host "Unlock the phone, keep the screen on, and press Enter to start" | Out-Null
}
Invoke-Adb @("shell", "input", "keyevent", "KEYCODE_WAKEUP") -AllowFail | Out-Null

# ---------------------------------------------------------------- run
$all = @($spec.cases)
$selected = $all
if ($Cases.Count -gt 0) {
    $wanted = @($Cases | ForEach-Object { $_ -split "," } | ForEach-Object { $_.Trim() })
    $selected = @($all | Where-Object { $wanted -contains $_.id })
}
$auto = @($selected | Where-Object { $_.status -eq "automated" })
$screens = @($selected | Where-Object { $_.activity -and ($_.status -eq "automated" -or $_.status -eq "manual-screen") })
$activities = @($screens | ForEach-Object { $_.activity } | Select-Object -Unique)
$shotsDir = Join-Path $OutDir "screenshots"
New-Item -ItemType Directory -Force -Path $shotsDir | Out-Null

function Get-Probe {
    param([string]$Token)
    $lines = Invoke-Adb @("logcat", "-d", "-s", "${tag}:I") -AllowFail
    $found = @()
    foreach ($line in $lines) {
        if ($line -match "token=(\S+) case=(\S+) result=(\S+) detail=(\S*)" -and $Matches[1] -eq $Token) {
            $found += [pscustomobject]@{ case = $Matches[2]; result = $Matches[3]; detail = $Matches[4] }
        }
    }
    return , $found
}

function Save-Screenshot {
    param([string]$Path)
    $remote = "/data/local/tmp/mvpsync-e2e.png"
    Invoke-Adb @("shell", "screencap", "-p", $remote) -AllowFail | Out-Null
    Invoke-Adb @("pull", $remote, $Path) -AllowFail | Out-Null
    Invoke-Adb @("shell", "rm", "-f", $remote) -AllowFail | Out-Null
}

$observed = @{}   # "variant|case" -> @{ result; detail }
$targets = @{}
$runId = Get-Random -Maximum 99999
foreach ($v in $Variants) {
    Write-Host ""
    Write-Host "=== $v ==="
    Invoke-Adb @("uninstall", $pkg) -AllowFail | Out-Null
    Invoke-Adb @("install", "-r", "-t", (Join-Path $ApkDir "$v.apk")) | Out-Null
    $dump = (Invoke-Adb @("shell", "dumpsys", "package", $pkg)) -join "`n"
    $targets[$v] = if ($dump -match "targetSdk=(\d+)") { [int]$Matches[1] } else { 0 }
    Write-Host "Installed $v.apk (targetSdk=$($targets[$v]))"
    foreach ($perm in @($auto | Where-Object { $_.grant } | ForEach-Object { $_.grant } | Select-Object -Unique)) {
        Invoke-Adb @("shell", "pm", "grant", $pkg, $perm) -AllowFail | Out-Null
    }

    foreach ($activity in $activities) {
        $here = @($screens | Where-Object { $_.activity -eq $activity })
        $action = "none"
        $wait = 2
        foreach ($c in $here) {
            if ($c.action -and $c.action -ne "none") { $action = $c.action }
            if ($c.wait -and [int]$c.wait -gt $wait) { $wait = [int]$c.wait }
        }
        $token = "r$runId-$v-" + ($activity.TrimStart(".") -replace "[^A-Za-z0-9]", "")
        Invoke-Adb @("shell", "am", "force-stop", $pkg) -AllowFail | Out-Null
        Invoke-Adb @("shell", "am", "start", "-W", "-n", "$pkg/$activity", "--es", "token", $token) | Out-Null
        switch ($action) {
            "back" {
                Start-Sleep -Milliseconds 1500
                Invoke-Adb @("shell", "input", "keyevent", "KEYCODE_BACK") | Out-Null
                Start-Sleep -Seconds $wait
            }
            "home" {
                Start-Sleep -Milliseconds 800
                Invoke-Adb @("shell", "input", "keyevent", "KEYCODE_HOME") | Out-Null
                Start-Sleep -Seconds $wait
            }
            default {
                Start-Sleep -Seconds $wait
            }
        }
        if (@($here | Where-Object { $_.screenshot }).Count -gt 0) {
            $name = "$v-" + $activity.TrimStart(".") + ".png"
            Save-Screenshot (Join-Path $shotsDir $name)
        }
        $probe = Get-Probe $token
        Invoke-Adb @("shell", "am", "force-stop", $pkg) -AllowFail | Out-Null
        foreach ($case in @($here | Where-Object { $_.status -eq "automated" })) {
            $lines = @($probe | Where-Object { $_.case -eq $case.id })
            $result = ""
            $detail = ""
            if ($case.action -eq "back") {
                if (@($lines | Where-Object { $_.result -eq "handled" }).Count -gt 0) { $result = "handled" }
                elseif (@($lines | Where-Object { $_.result -eq "ready" }).Count -gt 0) { $result = "not-handled" }
            } elseif ($lines.Count -gt 0) {
                $result = $lines[-1].result
                $detail = $lines[-1].detail
            }
            $observed["$v|$($case.id)"] = @{ result = $result; detail = $detail }
            $shown = if ($result) { $result } else { "no output" }
            Write-Host ("  {0,-8} {1}" -f $case.id, $shown)
        }
    }
}
if (-not $KeepApp) { Invoke-Adb @("uninstall", $pkg) -AllowFail | Out-Null }

# ---------------------------------------------------------------- judge
function Get-Outcome {
    param($Case, [string]$Result)
    if (-not $Result) { return "no-output" }
    if (@($Case.old) -contains $Result) { return "old" }
    if (@($Case.new) -contains $Result) { return "new" }
    if ($Case.skip -and (@($Case.skip) -contains $Result)) { return "skip" }
    return "unexpected"
}

$rows = @()
foreach ($case in $auto) {
    $cells = [ordered]@{}
    $verdicts = @()
    foreach ($v in $Variants) {
        if ($case.id -eq "SDK-001") {
            $want = if ($v -eq "before") { $BaseSdk } else { $TargetSdk }
            $ok = $targets[$v] -eq $want
            $cells[$v] = "targetSdk=$($targets[$v])"
            $verdicts += $(if ($ok) { "match" } else { "mismatch" })
            continue
        }
        $sourceId = if ($case.from) { $case.from } else { $case.id }
        $source = $all | Where-Object { $_.id -eq $sourceId } | Select-Object -First 1
        $o = $observed["$v|$sourceId"]
        $result = if ($o) { $o.result } else { "" }
        $outcome = Get-Outcome $source $result
        $expect = $case.expect.$v
        $verdict = "inconclusive"
        if ($api -lt [int]$case.min_api -and $expect -eq "new") { $verdict = "needs-newer-android" }
        elseif ($expect -eq "any") { $verdict = "recorded" }
        elseif ($outcome -eq $expect) { $verdict = "match" }
        elseif ($outcome -eq "old" -or $outcome -eq "new") { $verdict = "mismatch" }
        $verdicts += $verdict
        $label = if ($result) { $result } else { "no output" }
        $cells[$v] = "$label ($verdict)"
    }
    $overall = "Confirmed"
    if ($verdicts -contains "mismatch") { $overall = "Not confirmed" }
    elseif ($verdicts -contains "needs-newer-android") { $overall = "Needs newer Android" }
    elseif (@($verdicts | Where-Object { $_ -ne "match" -and $_ -ne "recorded" }).Count -gt 0) { $overall = "Inconclusive" }
    $rows += [pscustomobject]@{ id = $case.id; check = $case.check; cells = $cells; verdict = $overall; look = $case.look }
}

# ---------------------------------------------------------------- report
$md = New-Object System.Collections.Generic.List[string]
$md.Add("# Phone E2E report")
$md.Add("")
$md.Add("- Device: $model, Android $release (API $api)")
$md.Add("- Run: $(Get-Date -Format 'yyyy-MM-dd HH:mm') local time")
$md.Add("- Builds: " + (($Variants | ForEach-Object { "$_ = $($spec.variants.$_)" }) -join "; "))
$md.Add("")
$counts = $rows | Group-Object verdict | ForEach-Object { "$($_.Count) $($_.Name.ToLower())" }
$md.Add("**Automated checks:** $($rows.Count) run, " + ($counts -join ", ") + ".")
$md.Add("")
$md.Add("| Check | What it tests | " + ($Variants -join " | ") + " | Verdict |")
$md.Add("|---|---|" + (($Variants | ForEach-Object { "---" }) -join "|") + "|---|")
foreach ($r in $rows) {
    $vals = $Variants | ForEach-Object { $r.cells[$_] }
    $md.Add("| $($r.id) | $($r.check) | " + ($vals -join " | ") + " | **$($r.verdict)** |")
}
$md.Add("")
$md.Add("Confirmed means each build behaved the way the recipe says: the old behaviour on the before build, the new one once the target SDK is raised, and the fix working where mvpsync can fix it.")
$md.Add("")
$manualScreens = @($selected | Where-Object { $_.status -eq "manual-screen" })
if ($manualScreens.Count -gt 0) {
    $md.Add("## Look at these screenshots")
    $md.Add("")
    foreach ($c in $manualScreens) {
        $files = ($Variants | ForEach-Object { "screenshots/$_-" + $c.activity.TrimStart(".") + ".png" }) -join ", "
        $md.Add("- **$($c.id):** $($c.look) Files: $files")
    }
    $md.Add("")
}
$md.Add("## Screenshots of the automated checks")
$md.Add("")
foreach ($r in $rows | Where-Object { $_.look }) {
    $md.Add("- **$($r.id):** $($r.look)")
}
$md.Add("")
$manual = @($selected | Where-Object { $_.status -eq "manual" })
if ($manual.Count -gt 0) {
    $md.Add("## Checks that need a person (not run)")
    $md.Add("")
    foreach ($c in $manual) { $md.Add("- **$($c.id):** $($c.why) $($c.look)") }
    $md.Add("")
}
$notPhone = @($selected | Where-Object { $_.status -eq "not-phone" })
if ($notPhone.Count -gt 0) {
    $md.Add("## Not tested on a phone")
    $md.Add("")
    foreach ($c in $notPhone) { $md.Add("- **$($c.id):** $($c.why)") }
}
$reportPath = Join-Path $OutDir "report.md"
$md | Out-File -Encoding utf8 $reportPath

$json = foreach ($r in $rows) {
    $o = [ordered]@{ id = $r.id; verdict = $r.verdict }
    foreach ($v in $Variants) {
        $sourceId = if ($r.id -eq "E2E-020") { "E2E-010" } else { $r.id }
        $ob = $observed["$v|$sourceId"]
        $o[$v] = [ordered]@{ cell = $r.cells[$v]; detail = $(if ($ob) { $ob.detail } else { "" }) }
    }
    [pscustomobject]$o
}
[ordered]@{ device = $model; android = $release; api = $api; targets = $targets; checks = @($json) } |
    ConvertTo-Json -Depth 6 | Out-File -Encoding utf8 (Join-Path $OutDir "results.json")

Write-Host ""
Write-Host "Report: $reportPath"
foreach ($r in $rows) { Write-Host ("  {0,-8} {1}" -f $r.id, $r.verdict) }
if ($FailOnMismatch -and @($rows | Where-Object { $_.verdict -eq "Not confirmed" }).Count -gt 0) {
    exit 1
}
exit 0
