param(
    [Parameter(Mandatory=$true)][Guid]$WorkspaceId
)
$ErrorActionPreference = 'Stop'
$sprintsideRoot = Split-Path -Parent $PSScriptRoot
$sprintsideEnvironment = Join-Path $sprintsideRoot '.env.agent'
$sprintsideModel = Join-Path $sprintsideRoot 'test-results\meet-agent-models\tiny'
$sprintsideState = Join-Path $sprintsideRoot 'test-results\local-agent-host-id.txt'
$sprintsideSecurity = Join-Path $sprintsideRoot 'experiments\meet_agent\seccomp_profile.json'
if (!(Test-Path -LiteralPath $sprintsideEnvironment)) { throw 'Configure the private .env.agent file first.' }
if ((Get-Content -LiteralPath $sprintsideEnvironment -Raw) -notmatch '(?m)^\s*DATABASE_URL\s*=\s*["'']?postgres(?:ql)?(?:\+psycopg)?://') {
    throw 'Configure DATABASE_URL in the private .env.agent file before starting the worker.'
}
if (!(Test-Path -LiteralPath (Join-Path $sprintsideModel 'model.bin'))) { throw 'The local Whisper model has not been provisioned.' }
if (!(Test-Path -LiteralPath $sprintsideState)) {
    [Guid]::NewGuid().ToString() | Set-Content -LiteralPath $sprintsideState
}
$sprintsideHostId = [Guid](Get-Content -LiteralPath $sprintsideState -Raw).Trim()
$sprintsideExisting = docker ps -aq --filter 'name=^sprintside-meet-agent$'
if ($sprintsideExisting) { throw 'A sprintside-meet-agent container already exists. Inspect it before starting another.' }
$sprintsideArguments = @(
    'run','-d','--name','sprintside-meet-agent','--init','--restart','unless-stopped','--shm-size','1g',
    '--security-opt',('seccomp=' + $sprintsideSecurity),
    '--env','MEETING_AGENT_ENV_FILE=/config/agent.env',
    '--mount',('type=bind,source=' + $sprintsideEnvironment + ',target=/config/agent.env,readonly'),
    '--mount',('type=bind,source=' + $sprintsideModel + ',target=/models/whisper,readonly'),
    '--mount','type=volume,source=sprintside-captures,target=/captures',
    'sprintside-meeting-agent:local','--workspace-id',$WorkspaceId.ToString(),
    '--host-id',$sprintsideHostId.ToString(),'--model-path','/models/whisper','--output','/captures'
)
& docker @sprintsideArguments
if ($LASTEXITCODE -ne 0) { throw 'The local agent container did not start.' }
Write-Output 'Local agent container started. Check docker logs sprintside-meet-agent for startup validation.'
