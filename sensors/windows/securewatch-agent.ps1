<#
.SYNOPSIS
  Ships security events from the Windows Security log to SecureWatch.

.DESCRIPTION
  Reads logons, failed logons, lockouts, account and group changes and a cleared log,
  and sends them to the SecureWatch intake API every few seconds. Needs Windows PowerShell 5.1
  or later, nothing else. Reading the Security log needs administrator rights.

  Install once, in an Administrator PowerShell (asks for the sensor key, hidden):
    .\securewatch-agent.ps1 -Install -Url http://192.168.114.1:8100
  If the key cannot be pasted there, give it with -Key "sw_..." instead.

  Then it starts with Windows, as SYSTEM. Other uses:
    .\securewatch-agent.ps1 -Url http://192.168.114.1:8100 -DryRun    # show, do not send
    .\securewatch-agent.ps1 -Uninstall
#>
[CmdletBinding(DefaultParameterSetName = "Run")]
param(
    [Parameter(ParameterSetName = "Run", Mandatory = $true)]
    [Parameter(ParameterSetName = "Install", Mandatory = $true)]
    [ValidatePattern("^https?://")]
    [string] $Url,
    [Parameter(ParameterSetName = "Install")] [switch] $Install,
    # Only when the key cannot be pasted at the prompt; it then stays in the command history.
    [Parameter(ParameterSetName = "Install")] [string] $Key,
    [Parameter(ParameterSetName = "Uninstall")] [switch] $Uninstall,
    [Parameter(ParameterSetName = "Run")] [switch] $DryRun,
    [Parameter(ParameterSetName = "Run")] [ValidateRange(1, 60)] [int] $PollSeconds = 2,
    [Parameter(ParameterSetName = "Run")] [ValidateRange(0, 1440)] [int] $BackfillMinutes = 0
)

$ErrorActionPreference = "Stop"
$Home_ = Join-Path $env:ProgramData "SecureWatch"
$KeyFile = Join-Path $Home_ "sensor-key.txt"
$StateFile = Join-Path $Home_ "last-record.txt"
$TaskName = "SecureWatch agent"
$Batch = 200

# Event ID -> SecureWatch event type.
$Types = @{
    4624 = "login_success"
    4625 = "login_failed"
    4740 = "rate_limit_exceeded"   # account locked out
    4720 = "privilege_change"      # account created
    4726 = "privilege_change"      # account deleted
    4728 = "privilege_change"      # added to a global security group
    4732 = "privilege_change"      # added to a local group, e.g. Administrators
    4756 = "privilege_change"      # added to a universal security group
    1102 = "suspicious_file_access" # Security log cleared
}
# Interactive, network, unlock, remote desktop, cached. Service and batch logons are noise.
$LogonTypes = @("2", "3", "7", "10", "11")
$Services = @("SYSTEM", "LOCAL SERVICE", "NETWORK SERVICE", "ANONYMOUS LOGON", "-", "")

function Test-Admin {
    $me = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    return $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Protect-Folder {
    New-Item -ItemType Directory -Force -Path $Home_ | Out-Null
    # Only SYSTEM and administrators may read the key.
    & icacls $Home_ /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" | Out-Null
}

function Install-Agent {
    if (-not (Test-Admin)) { throw "Run this in an Administrator PowerShell." }
    Protect-Folder
    if ($Key) {
        $plain = $Key -replace "[^\x21-\x7E]", ""
    } else {
        $secure = Read-Host "Sensor key from SecureWatch (input hidden)" -AsSecureString
        $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto(
            [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)) -replace "[^\x21-\x7E]", ""
    }
    if ($plain -cnotmatch "\Asw_[A-Za-z0-9]+\.[A-Za-z0-9_\-]{20,200}\z") { throw "That does not look like a sensor key." }
    Set-Content -Path $KeyFile -Value $plain -NoNewline -Encoding ASCII
    $target = Join-Path $Home_ "securewatch-agent.ps1"
    if ($PSCommandPath -ne $target) { Copy-Item -Force $PSCommandPath $target }

    # Make sure Windows records what the agent reads (by GUID, so any language works).
    foreach ($guid in @(
            "{0CCE9215-69AE-11D9-BED3-505054503030}",  # Logon
            "{0CCE9217-69AE-11D9-BED3-505054503030}",  # Account Lockout
            "{0CCE9235-69AE-11D9-BED3-505054503030}",  # User Account Management
            "{0CCE9237-69AE-11D9-BED3-505054503030}")) { # Security Group Management
        & auditpol /set /subcategory:$guid /success:enable /failure:enable | Out-Null
    }

    $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument (
        "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$target`" -Url `"$Url`"")
    $trigger = New-ScheduledTaskTrigger -AtStartup
    $principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal `
        -Settings $settings -Force | Out-Null
    Start-ScheduledTask -TaskName $TaskName
    Write-Host "Installed. The agent runs now and at every start. Events go to $Url."
}

function Uninstall-Agent {
    if (-not (Test-Admin)) { throw "Run this in an Administrator PowerShell." }
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    }
    Write-Host "Removed the scheduled task. The key is still in $KeyFile; delete that folder if you no longer need it."
}

function Get-Field($data, [string] $name) {
    $node = $data | Where-Object { $_.Name -eq $name } | Select-Object -First 1
    if ($null -eq $node) { return "" }
    return [string] $node.'#text'
}

function ConvertTo-Ip([string] $value) {
    $value = ($value -replace "%.*$", "").Trim()
    $parsed = $null
    if ($value -in @("", "-", "::1") -or -not [Net.IPAddress]::TryParse($value, [ref] $parsed)) { return "127.0.0.1" }
    return $parsed.ToString()
}

function Get-Name([string] $sid, [string] $fallback) {
    try {
        return ([Security.Principal.SecurityIdentifier] $sid).Translate([Security.Principal.NTAccount]).Value
    } catch { return $fallback }
}

function ConvertTo-SecureWatchEvent($record) {
    $id = [int] $record.Id
    $kind = $Types[$id]
    $xml = [xml] $record.ToXml()
    $data = $xml.Event.EventData.Data
    $computer = $record.MachineName
    $user = Get-Field $data "TargetUserName"
    $ip = "127.0.0.1"
    $logonType = ""
    switch ($id) {
        4624 {
            $logonType = Get-Field $data "LogonType"
            if ($logonType -notin $LogonTypes -or $user -in $Services -or $user.EndsWith('$') -or
                $user -match "^(DWM|UMFD)-") { return $null }
            $ip = ConvertTo-Ip (Get-Field $data "IpAddress")
            $text = "Windows logon of $user on $computer (logon type $logonType)"
        }
        4625 {
            $logonType = Get-Field $data "LogonType"
            $ip = ConvertTo-Ip (Get-Field $data "IpAddress")
            $text = "Failed Windows logon for $user on $computer (logon type $logonType, status $(Get-Field $data 'SubStatus'))"
        }
        4740 { $text = "Account $user locked out on $computer after failed logons" }
        4720 { $text = "Account $user created on $computer by $(Get-Field $data 'SubjectUserName')" }
        4726 { $text = "Account $user deleted on $computer by $(Get-Field $data 'SubjectUserName')" }
        { $_ -in 4728, 4732, 4756 } {
            $group = $user
            $user = Get-Name (Get-Field $data "MemberSid") (Get-Field $data "MemberName")
            $text = "$user added to group $group on $computer by $(Get-Field $data 'SubjectUserName')"
        }
        1102 {
            $user = [string] $xml.Event.UserData.LogFileCleared.SubjectUserName
            $text = "Security log cleared on $computer by $user"
        }
    }
    if ($user -match "\\") { $user = $user.Split("\")[-1] }
    $ev = [ordered] @{
        occurred_at = $record.TimeCreated.ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ss.fffZ")
        source_ip   = $ip
        event_type  = $kind
        description = $text.Substring(0, [Math]::Min(1000, $text.Length))
        raw         = [ordered] @{ windows_event_id = $id; record_id = $record.RecordId; computer = $computer; logon_type = $logonType }
    }
    if ($user -and $user -notin $Services) { $ev.username = $user.Substring(0, [Math]::Min(128, $user.Length)) }
    return $ev
}

function Read-NewRecords([long] $after) {
    $ids = ($Types.Keys | ForEach-Object { "EventID=$_" }) -join " or "
    $query = "*[System[($ids) and EventRecordID > $after]]"
    try {
        return @(Get-WinEvent -LogName Security -FilterXPath $query -MaxEvents 500 -Oldest -ErrorAction Stop)
    } catch [Exception] {
        if ($_.FullyQualifiedErrorId -like "NoMatchingEventsFound*") { return @() }
        throw
    }
}

function Send-Batch($events, [string] $key) {
    $json = @{ events = @($events) } | ConvertTo-Json -Depth 5 -Compress
    $body = [Text.Encoding]::UTF8.GetBytes($json)
    Invoke-RestMethod -Method Post -Uri "$($Url.TrimEnd('/'))/api/v1/ingest/events" -Body $body `
        -ContentType "application/json; charset=utf-8" -Headers @{ "X-API-Key" = $key } -TimeoutSec 15 | Out-Null
}

function Start-Agent {
    if (-not (Test-Admin)) { throw "Reading the Security log needs an Administrator PowerShell." }
    $key = $env:SECUREWATCH_API_KEY
    if (-not $key -and (Test-Path $KeyFile)) { $key = Get-Content $KeyFile -Raw }
    # Pasting can add invisible characters, which no HTTP header may contain.
    if ($key) { $key = $key -replace "[^\x21-\x7E]", "" }
    if (-not $key -and -not $DryRun) { throw "No sensor key. Run with -Install first, or set SECUREWATCH_API_KEY." }

    if (Test-Path $StateFile) {
        $last = [long] (Get-Content $StateFile -Raw).Trim()
    } else {
        # Start with what happens from now on, or the last few minutes if asked.
        $newest = Get-WinEvent -LogName Security -MaxEvents 1
        $last = $newest.RecordId
        if ($BackfillMinutes -gt 0) {
            $from = (Get-Date).AddMinutes(-$BackfillMinutes)
            $oldest = Get-WinEvent -FilterHashtable @{ LogName = "Security"; StartTime = $from } -MaxEvents 100000 -ErrorAction SilentlyContinue |
                Select-Object -Last 1
            if ($oldest) { $last = $oldest.RecordId - 1 }
        }
    }
    Write-Host "SecureWatch agent: watching the Security log of $env:COMPUTERNAME, sending to $Url"

    $pending = New-Object System.Collections.ArrayList
    $pendingLast = $last
    $delay = $PollSeconds
    while ($true) {
        try {
            if ($pending.Count -lt 5000) {
                foreach ($record in (Read-NewRecords $pendingLast)) {
                    $pendingLast = $record.RecordId
                    $ev = ConvertTo-SecureWatchEvent $record
                    if ($ev) { [void] $pending.Add($ev) }
                }
            }
            while ($pending.Count -gt 0) {
                $chunk = @($pending.GetRange(0, [Math]::Min($Batch, $pending.Count)))
                if ($DryRun) {
                    $chunk | ForEach-Object { Write-Host ("{0}  {1,-22} {2,-15} {3}" -f $_.occurred_at, $_.event_type, $_.source_ip, $_.description) }
                } else {
                    Send-Batch $chunk $key
                }
                $pending.RemoveRange(0, $chunk.Count)
            }
            # Remember progress only when everything up to here has been delivered.
            if (-not $DryRun -and $pendingLast -ne $last) {
                New-Item -ItemType Directory -Force -Path $Home_ | Out-Null
                Set-Content -Path $StateFile -Value $pendingLast -Encoding ASCII
                $last = $pendingLast
            }
            $delay = $PollSeconds
        } catch {
            $status = $_.Exception.Response.StatusCode.value__
            if ($status -in 401, 403) { Write-Warning "SecureWatch refused the sensor key. Create a new sensor and run -Install again." }
            elseif ($status -eq 422) {
                Write-Warning "SecureWatch rejected a batch: $($_.ErrorDetails.Message). Skipping it."
                $pending.Clear()
            } else { Write-Warning "Could not reach SecureWatch ($($_.Exception.Message)). Will retry." }
            $delay = [Math]::Min(60, $delay * 2)
        }
        Start-Sleep -Seconds $delay
    }
}

if ($Install) { Install-Agent }
elseif ($Uninstall) { Uninstall-Agent }
else { Start-Agent }
