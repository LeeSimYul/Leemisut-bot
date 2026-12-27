<#
이미숫 봇 DB 지킴이(KslGuard) 설치. 관리자 권한은 필요 없습니다.

  powershell -ExecutionPolicy Bypass -File ops\windows\install.ps1
  powershell -ExecutionPolicy Bypass -File ops\windows\install.ps1 -ResetSecret   # 접속 주소를 새로 넣을 때
  powershell -ExecutionPolicy Bypass -File ops\windows\install.ps1 -CheckOnly     # 아무것도 바꾸지 않고 작업 정의만 검사

하는 일
  1. 폴더를 만들고, 권한을 지금 사용자와 SYSTEM 만으로 좁힙니다 (상속 끔).
  2. 읽기 전용 접속 주소를 받아 지금 사용자만 풀 수 있게(DPAPI) 암호화해 둡니다. 화면과 기록에는 남기지 않습니다.
  3. 읽기 계정 점검(check-reader)을 돌립니다. 통과하지 못하면 예약 작업을 등록하지 않고 멈춥니다.
  4. 예약 작업 3개를 등록합니다: 백업 매일 04:00, 감시 5분마다, 복원 연습 매달 1일 05:00.
     다시 실행하면 같은 이름의 작업을 갈아 끼웁니다.
  5. 백업과 복원 연습을 한 번씩 바로 돌려 결과를 보여 줍니다.
#>
[CmdletBinding()]
param(
    [string]$BotDir = '',
    [string]$GuardDir = 'C:\ProgramData\KslGuard',
    [string]$BackupRoot = 'E:\KSL-Backups\leemisut-db',
    [switch]$ResetSecret,
    [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3

$TaskPath = '\KslGuard\'
$Entropy = 'KslGuard-reader-v1'   # ops\secret_store.py 의 ENTROPY 와 같아야 합니다
$SecretFile = 'reader-dsn.bin'    # ops\secret_store.py 의 SECRET_FILE (secret\ 아래)
$FirstRunTimeoutSeconds = 900
$Invariant = [Globalization.CultureInfo]::InvariantCulture

function Write-Step([string]$Text) {
    Write-Host ''
    Write-Host "== $Text" -ForegroundColor Cyan
}

function Stop-Install([string]$Text) {
    Write-Host ''
    Write-Host $Text -ForegroundColor Red
    exit 1
}

function Get-FullPath([string]$Path) {
    return [IO.Path]::GetFullPath($Path).TrimEnd('\')
}

function ConvertTo-XmlText([string]$Text) {
    return [Security.SecurityElement]::Escape($Text)
}

function New-PrivateFolder([string]$Path) {
    New-Item -ItemType Directory -Force -Path $Path | Out-Null
    $security = New-Object Security.AccessControl.DirectorySecurity
    $security.SetAccessRuleProtection($true, $false)   # 상속을 끄고, 물려받던 권한은 버립니다
    $inherit = [Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
    $owners = @(
        [Security.Principal.WindowsIdentity]::GetCurrent().User,
        (New-Object Security.Principal.SecurityIdentifier 'S-1-5-18')   # SYSTEM
    )
    foreach ($sid in $owners) {
        $rule = New-Object Security.AccessControl.FileSystemAccessRule(
            $sid,
            [Security.AccessControl.FileSystemRights]::FullControl,
            $inherit,
            [Security.AccessControl.PropagationFlags]::None,
            [Security.AccessControl.AccessControlType]::Allow)
        $security.AddAccessRule($rule)
    }
    (Get-Item -LiteralPath $Path).SetAccessControl($security)
}

function Save-ReaderSecret([string]$Path) {
    Add-Type -AssemblyName System.Security
    Write-Host '읽기 전용 접속 주소를 붙여 넣고 Enter 를 눌러 주세요. 글자는 화면에 보이지 않습니다.'
    Write-Host '(Supabase 에서 만든 leemisut_reader 계정 주소입니다. 봇의 DATABASE_URL 이 아닙니다.)'
    $secure = Read-Host -AsSecureString '읽기 전용 접속 주소'
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try {
        $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr).Trim()
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
        $secure.Dispose()
    }
    if ($plain -notmatch '^postgres(ql)?://') {
        $plain = $null
        Stop-Install '접속 주소는 postgresql:// 로 시작해야 합니다. 다시 실행해 주세요.'
    }
    $bytes = (New-Object Text.UTF8Encoding $false).GetBytes($plain)   # BOM 없는 UTF-8
    $plain = $null
    try {
        $sealed = [Security.Cryptography.ProtectedData]::Protect(
            $bytes,
            [Text.Encoding]::ASCII.GetBytes($Entropy),
            [Security.Cryptography.DataProtectionScope]'CurrentUser')
    } finally {
        [Array]::Clear($bytes, 0, $bytes.Length)
    }
    [IO.File]::WriteAllBytes($Path, $sealed)
    Write-Host "암호화해 저장했습니다: $Path"
}

function Get-JobArguments([string]$Job) {
    return ('"{0}" {1} --guard-dir "{2}" --backup-root "{3}"' -f $RunJob, $Job, $GuardDir, $BackupRoot)
}

function New-TaskXml([hashtable]$Task) {
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $description = ConvertTo-XmlText $Task.Description
    $command = ConvertTo-XmlText $PythonW
    $arguments = ConvertTo-XmlText (Get-JobArguments $Task.Job)
    $workDir = ConvertTo-XmlText $BotDir
    return @"
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Author>KslGuard install.ps1</Author>
    <Description>$description</Description>
  </RegistrationInfo>
  <Triggers>
    $($Task.Trigger)
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>$user</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>$($Task.Limit)</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>$command</Command>
      <Arguments>$arguments</Arguments>
      <WorkingDirectory>$workDir</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"@
}

function Test-TaskXml([string]$Xml) {
    # 등록하지 않고 정의만 읽어 봅니다. 잘못된 정의면 여기서 예외가 납니다.
    $service = New-Object -ComObject Schedule.Service
    $service.Connect()
    $definition = $service.NewTask(0)
    $definition.XmlText = $Xml
}

function Invoke-FirstRun([string]$Name) {
    Start-ScheduledTask -TaskPath $TaskPath -TaskName $Name
    $deadline = (Get-Date).AddSeconds($FirstRunTimeoutSeconds)
    do {
        Start-Sleep -Seconds 3
        $state = [string](Get-ScheduledTask -TaskPath $TaskPath -TaskName $Name).State
    } while (($state -eq 'Running' -or $state -eq 'Queued') -and (Get-Date) -lt $deadline)
    return (Get-ScheduledTaskInfo -TaskPath $TaskPath -TaskName $Name).LastTaskResult
}

# ── 준비 ─────────────────────────────────────────────────────────
if (-not $BotDir) { $BotDir = Split-Path -Parent (Split-Path -Parent $PSScriptRoot) }
$BotDir = Get-FullPath $BotDir
$GuardDir = Get-FullPath $GuardDir
$BackupRoot = Get-FullPath $BackupRoot
$Python = Join-Path $BotDir 'venv\Scripts\python.exe'
$PythonW = Join-Path $BotDir 'venv\Scripts\pythonw.exe'   # 창이 뜨지 않는 파이썬 (수업 중에도 화면에 아무것도 안 뜸)
$RunJob = Join-Path $BotDir 'ops\run_job.py'
foreach ($required in @($Python, $PythonW, $RunJob)) {
    if (-not (Test-Path -LiteralPath $required)) {
        Stop-Install "필요한 파일이 없습니다: $required`n봇 폴더에 venv 가 있는지 확인해 주세요 (-BotDir 로 봇 폴더를 지정할 수 있습니다)."
    }
}

$today = (Get-Date).ToString('yyyy-MM-dd', $Invariant)
$now = (Get-Date).ToString("yyyy-MM-dd'T'HH:mm:ss", $Invariant)
$allMonths = (@('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
        'September', 'October', 'November', 'December') | ForEach-Object { "<$_ />" }) -join ''
$Tasks = @(
    @{
        Name        = 'Backup'
        Job         = 'backup'
        Limit       = 'PT30M'
        Description = '이미숫 봇 DB 를 읽기 전용 계정으로 매일 04:00 백업합니다 (일간 30개, 월간 12개 보관).'
        Trigger     = "<CalendarTrigger><StartBoundary>${today}T04:00:00</StartBoundary><Enabled>true</Enabled><ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay></CalendarTrigger>"
    },
    @{
        Name        = 'Watch'
        Job         = 'watch'
        Limit       = 'PT4M'
        Description = '5분마다 봇 하트비트 · DB 접속 · 백업 · 복원 연습 상태를 보고, 문제가 있으면 알립니다.'
        Trigger     = "<TimeTrigger><Repetition><Interval>PT5M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition><StartBoundary>$now</StartBoundary><Enabled>true</Enabled></TimeTrigger>"
    },
    @{
        Name        = 'RestoreDrill'
        Job         = 'drill'
        Limit       = 'PT30M'
        Description = '매달 1일 05:00, 최신 백업의 사본을 열어 읽기 · 쓰기를 해 봅니다. 원본과 Supabase 는 건드리지 않습니다.'
        Trigger     = "<CalendarTrigger><StartBoundary>${today}T05:00:00</StartBoundary><Enabled>true</Enabled><ScheduleByMonth><DaysOfMonth><Day>1</Day></DaysOfMonth><Months>$allMonths</Months></ScheduleByMonth></CalendarTrigger>"
    }
)

if ($CheckOnly) {
    foreach ($task in $Tasks) {
        Test-TaskXml (New-TaskXml $task)
        Write-Host "정의 확인: $TaskPath$($task.Name)"
    }
    Write-Host "작업 정의 $($Tasks.Count)개를 검사했습니다. 바뀐 것은 없습니다."
    exit 0
}

# ── 1. 폴더 ──────────────────────────────────────────────────────
Write-Step '1/5 폴더를 만들고 권한을 좁힙니다'
$SecretDir = Join-Path $GuardDir 'secret'
foreach ($folder in @($GuardDir, $SecretDir, (Join-Path $GuardDir 'logs'), $BackupRoot)) {
    try {
        New-PrivateFolder $folder
        Write-Host "  $folder"
    } catch {
        Stop-Install ("폴더를 준비하지 못했습니다: $folder`n$($_.Exception.Message)`n" +
            '백업 드라이브가 연결되어 있는지 확인하고, 다른 곳에 두려면 -BackupRoot 로 지정해 주세요.')
    }
}

# ── 2. 접속 주소 ─────────────────────────────────────────────────
Write-Step '2/5 읽기 전용 접속 주소'
$SecretPath = Join-Path $SecretDir $SecretFile
$savedNow = $false
if ($ResetSecret -or -not (Test-Path -LiteralPath $SecretPath)) {
    Save-ReaderSecret $SecretPath
    $savedNow = $true
} else {
    Write-Host "  이미 저장되어 있습니다 ($SecretPath). 새로 넣으려면 -ResetSecret 을 붙여 실행하세요."
}

# ── 3. 읽기 계정 점검 ────────────────────────────────────────────
Write-Step '3/5 읽기 계정 점검 (읽기는 되고, 쓰기는 거부되어야 합니다)'
& $Python $RunJob 'check-reader' '--guard-dir' $GuardDir '--backup-root' $BackupRoot
if ($LASTEXITCODE -ne 0) {
    if ($savedNow) {
        Remove-Item -LiteralPath $SecretPath -Force
        Write-Host '  방금 저장한 접속 주소는 지웠습니다. 다시 실행하면 새로 묻습니다.'
    }
    Stop-Install '읽기 계정 점검을 통과하지 못해 예약 작업을 등록하지 않았습니다. 위 결과를 확인해 주세요.'
}

try {
    if (-not [Diagnostics.EventLog]::SourceExists('PcGuard')) {
        Write-Warning 'PcGuard 이벤트 원본이 없습니다. PC 경비원(pc-guard)을 먼저 설치해야 알림이 디스코드로 갑니다. 그 전까지 알림은 logs\alert-fallback.log 에만 남습니다.'
    }
} catch {
    Write-Warning "PcGuard 이벤트 원본을 확인하지 못했습니다 ($($_.Exception.GetType().Name)). 설치 뒤 alert-test 로 확인해 주세요."
}

# ── 4. 예약 작업 ─────────────────────────────────────────────────
Write-Step '4/5 예약 작업 등록'
foreach ($task in $Tasks) {
    try {
        Register-ScheduledTask -TaskPath $TaskPath -TaskName $task.Name -Xml (New-TaskXml $task) -Force | Out-Null
        Write-Host "  등록: $TaskPath$($task.Name)"
    } catch {
        Stop-Install ("예약 작업 $($task.Name) 을(를) 등록하지 못했습니다: $($_.Exception.Message)`n" +
            "'\KslGuard\' 작업 폴더를 만들 수 없다는 오류라면, PowerShell 을 관리자로 열어 이 스크립트를 한 번 더 실행해 주세요.`n" +
            '그래도 작업은 관리자가 아닌 지금 사용자 계정으로 돕니다.')
    }
}

# ── 5. 첫 실행 ───────────────────────────────────────────────────
Write-Step '5/5 백업과 복원 연습을 한 번씩 돌립니다 (몇 분 걸릴 수 있습니다)'
$failed = $false
foreach ($first in @(@{ Name = 'Backup'; Log = 'backup.log' }, @{ Name = 'RestoreDrill'; Log = 'drill.log' })) {
    $code = Invoke-FirstRun $first.Name
    if ($code -eq 0) {
        Write-Host "  $($first.Name): 성공" -ForegroundColor Green
    } else {
        $failed = $true
        Write-Host "  $($first.Name): 실패 (코드 $code). $(Join-Path $GuardDir "logs\$($first.Log)") 를 확인해 주세요." -ForegroundColor Red
    }
}

Write-Host ''
Write-Host '설치를 마쳤습니다.' -ForegroundColor Green
Write-Host "  백업 폴더: $BackupRoot"
Write-Host "  기록 폴더: $(Join-Path $GuardDir 'logs')"
Write-Host '  다음으로 알림 시험을 해 보세요 (디스코드 PC 경비원 채널에 "알림 시험"이 올라오면 정상):'
Write-Host "    & `"$Python`" `"$RunJob`" alert-test --guard-dir `"$GuardDir`" --backup-root `"$BackupRoot`""
Write-Host '  봇 새 버전을 배포하기 전에는 감시가 "아직 하트비트가 없어요"를 하루 한 번 알립니다. 정상입니다.'
if ($failed) { exit 1 }
exit 0
