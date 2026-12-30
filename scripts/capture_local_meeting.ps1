param(
    [Parameter(Mandatory=$true)]
    [ValidatePattern('^https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}$')]
    [string]$MeetingUrl,
    [ValidateRange(1,120)][int]$MaxMinutes = 5,
    [switch]$ConsentConfirmed,
    [switch]$JoinOnly
)
$ErrorActionPreference = 'Stop'
if ($ConsentConfirmed -eq $JoinOnly) { throw 'Choose -JoinOnly, or -ConsentConfirmed to enable audio capture and local transcription.' }
$sprintsideRoot = Split-Path -Parent $PSScriptRoot
$sprintsideModel = Join-Path $sprintsideRoot 'test-results\meet-agent-models\tiny'
$sprintsideSecurity = Join-Path $sprintsideRoot 'experiments\meet_agent\seccomp_profile.json'
if (!$JoinOnly -and !(Test-Path -LiteralPath (Join-Path $sprintsideModel 'model.bin'))) {
    throw 'Provision the local Whisper model before recording.'
}
$sprintsideRunId = [Guid]::NewGuid().ToString()
$sprintsideContainer = 'sprintside-capture-' + $sprintsideRunId.Substring(0,8)
$sprintsideArguments = @(
    'run','--name',$sprintsideContainer,'--init','--shm-size','1g',
    '--security-opt',('seccomp=' + $sprintsideSecurity),
    '--mount','type=volume,source=sprintside-captures,target=/captures'
)
if (!$JoinOnly) {
    $sprintsideArguments += @('--mount',('type=bind,source=' + $sprintsideModel + ',target=/models/whisper,readonly'))
}
$sprintsideArguments += @(
    '--entrypoint','python','sprintside-meeting-agent:local','scripts/local_capture_container.py',
    '--meeting-url',$MeetingUrl,'--output','/captures','--run-id',$sprintsideRunId,
    '--max-minutes',$MaxMinutes.ToString()
)
if ($JoinOnly) { $sprintsideArguments += '--join-only' }
else { $sprintsideArguments += @('--consent-confirmed','--transcribe-model','/models/whisper') }
Write-Output ('Container ' + $sprintsideContainer)
Write-Output ('Private capture directory /captures/' + $sprintsideRunId)
& docker @sprintsideArguments
$sprintsideExitCode = $LASTEXITCODE
Write-Output ('Run files are retained in the sprintside-captures volume. Container ' + $sprintsideContainer)
$sprintsideExport = Join-Path $sprintsideRoot ('test-results\local-meeting-output\' + $sprintsideRunId)
New-Item -ItemType Directory -Path $sprintsideExport -Force | Out-Null
$sprintsideExportAcl = Get-Acl -LiteralPath $sprintsideExport
$sprintsideExportAcl.SetAccessRuleProtection($true,$false)
foreach ($sprintsideSid in @(
    [System.Security.Principal.WindowsIdentity]::GetCurrent().User,
    [System.Security.Principal.SecurityIdentifier]::new('S-1-5-18'),
    [System.Security.Principal.SecurityIdentifier]::new('S-1-5-32-544')
)) {
    $sprintsideExportAcl.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new(
        $sprintsideSid,'FullControl','ContainerInherit,ObjectInherit','None','Allow'))
}
Set-Acl -LiteralPath $sprintsideExport -AclObject $sprintsideExportAcl
& docker cp ("${sprintsideContainer}:/captures/$sprintsideRunId/.") $sprintsideExport
if ($LASTEXITCODE -eq 0) { Write-Output ('Private run files exported to ' + $sprintsideExport) }
exit $sprintsideExitCode
