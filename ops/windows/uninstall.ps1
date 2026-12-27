<#
이미숫 봇 DB 지킴이(KslGuard) 예약 작업 지우기

  powershell -ExecutionPolicy Bypass -File ops\windows\uninstall.ps1

예약 작업 3개(Backup, Watch, RestoreDrill)만 지웁니다.
백업 파일과 암호화한 접속 주소, 기록은 그대로 둡니다. 지우는 방법은 끝에 안내합니다.
#>
[CmdletBinding()]
param(
    [string]$GuardDir = 'C:\ProgramData\KslGuard',
    [string]$BackupRoot = 'E:\KSL-Backups\leemisut-db'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3

$TaskPath = '\KslGuard\'
$TaskNames = @('Backup', 'Watch', 'RestoreDrill')

foreach ($name in $TaskNames) {
    $task = Get-ScheduledTask -TaskPath $TaskPath -TaskName $name -ErrorAction SilentlyContinue
    if ($null -eq $task) {
        Write-Host "  없음: $TaskPath$name"
        continue
    }
    Unregister-ScheduledTask -TaskPath $TaskPath -TaskName $name -Confirm:$false
    Write-Host "  지움: $TaskPath$name"
}

# 비어 있는 \KslGuard\ 작업 폴더도 정리합니다. 다른 작업이 남아 있으면 그대로 둡니다.
try {
    $service = New-Object -ComObject Schedule.Service
    $service.Connect()
    $service.GetFolder('\').DeleteFolder('KslGuard', 0)
    Write-Host "  지움: 작업 폴더 $TaskPath"
} catch {
    Write-Host "  작업 폴더 $TaskPath 는 그대로 두었습니다 ($($_.Exception.Message.Trim()))"
}

Write-Host ''
Write-Host '백업과 접속 주소는 그대로 두었습니다.' -ForegroundColor Yellow
Write-Host "  백업 파일:                 $BackupRoot"
Write-Host "  암호화한 접속 주소와 기록: $GuardDir"
Write-Host '완전히 없애려면 위 두 폴더를 탐색기에서 직접 지워 주세요.'
Write-Host '백업은 지우면 되돌릴 수 없으니, 필요하면 먼저 다른 곳에 복사해 두세요.'
Write-Host 'Supabase 읽기 계정(leemisut_reader)을 더 쓰지 않는다면 대시보드에서 비밀번호를 바꾸거나 계정을 지워 주세요.'
