# Register the B1 refresh-then-scan task on a UTC schedule (T-S2).
#
# The doc's original example used `New-ScheduledTaskTrigger -Daily -At "04:05"`,
# which is LOCAL time. On a machine set to Asia/Rangoon that fires at 21:35 UTC
# the previous day. This script converts the UTC schedule to the local wall-clock
# times the Task Scheduler needs, and prints what it registered.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\register_b1_schedule.ps1 -WhatIf
#   powershell -ExecutionPolicy Bypass -File scripts\register_b1_schedule.ps1
#
# -WhatIf prints the triggers and the action without registering anything.

[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$TaskName = "B1 refresh and scan",
    [string]$Root = "d:\Bybit Scalping",
    [string]$Python = "d:\Bybit Scalping\.venv\Scripts\python.exe",
    [string]$Spec = "specs\b1-btcusdt-h4-v1.json"
)

$ErrorActionPreference = "Stop"

# The schedule is defined in UTC: H4 closes at these hours, the scan runs five
# minutes later. Kept here as data so the conversion below is the only logic.
$UtcHours = 0, 4, 8, 12, 16, 20
$DelayMinutes = 5

function ConvertTo-LocalTriggerTime {
    <#
        The local wall-clock time for a UTC instant on a given date.

        `New-ScheduledTaskTrigger -Daily -At` interprets its argument as local
        time. Passing a DateTime with Kind=Utc does not help: the Task Scheduler
        converts it using the machine's offset, which is the behaviour that made
        the original example wrong. So the conversion is done here, explicitly,
        and the result is a local time the operator can read back.
    #>
    param([int]$UtcHour, [int]$Minute, [datetime]$Day)

    $utc = [datetime]::new($Day.Year, $Day.Month, $Day.Day, $UtcHour, $Minute, 0,
                           [System.DateTimeKind]::Utc)
    return [System.TimeZoneInfo]::ConvertTimeFromUtc($utc, [System.TimeZoneInfo]::Local)
}

$today = [datetime]::UtcNow.Date
$triggers = @()
$rows = @()

foreach ($hour in $UtcHours) {
    $local = ConvertTo-LocalTriggerTime -UtcHour $hour -Minute $DelayMinutes -Day $today
    $rows += [pscustomobject]@{
        Utc   = ("{0:D2}:{1:D2}" -f $hour, $DelayMinutes)
        Local = $local.ToString("HH:mm")
    }
    $triggers += New-ScheduledTaskTrigger -Daily -At $local.ToString("HH:mm")
}

Write-Host "Schedule (UTC -> local $([System.TimeZoneInfo]::Local.Id)):"
$rows | Format-Table -AutoSize | Out-String | Write-Host

# One action: refresh, then scan. The refresh may fail; the scan still runs so a
# stale feed produces a visible BLOCKED result rather than silence. The task's
# exit code is the scan's.
$command = "/c `"`"$Python`" `"$Root\scripts\refresh_bars.py`" & `"$Python`" `"$Root\scripts\b1_signal_scan.py`" --spec `"$Root\$Spec`"`""
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument $command -WorkingDirectory $Root

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable `
    -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

if ($PSCmdlet.ShouldProcess($TaskName, "Register scheduled task")) {
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers `
        -Settings $settings -Force | Out-Null
    Write-Host "Registered '$TaskName'."
    Write-Host "Verify with: Get-ScheduledTask -TaskName '$TaskName' | Get-ScheduledTaskInfo"
} else {
    Write-Host "WhatIf: would register '$TaskName' with the triggers above."
    Write-Host "Action: cmd.exe $command"
}
