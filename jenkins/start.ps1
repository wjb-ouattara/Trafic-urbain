# Starts Jenkins (Docker) and its Windows agent, the only one able to run Unity. The first time, Java is downloaded.
# Everything the agent uses is in D:\jenkins-agent, away from the project: its own Java, its own copy of the code.
. (Join-Path $PSScriptRoot '..\demo\common.ps1')
$ErrorActionPreference = 'Stop'
$Agent = 'D:\jenkins-agent'                 # also written in jenkins.yaml
$Address = 'http://localhost:8081'
$JavaRelease = 'jdk-21.0.13.1%2B2/OpenJDK21U-jre_x64_windows_hotspot_21.0.13.1_2.zip'
$JavaHash = 'e15ee1e54a5a3b38027a09cedfa87bc3348d7dd3ce50866dd3d9671d7fffc6c1'
Write-Host "`nJenkins`n"

$line = Select-String -Path '.env' -Pattern '^JENKINS_ADMIN_PASSWORD=(\S+)' -ErrorAction SilentlyContinue
if (-not $line) { Write-Problem 'ajoutez JENKINS_ADMIN_PASSWORD dans le fichier .env.'; exit 1 }
if (-not (Test-Command { docker info })) { Write-Problem 'ouvrez Docker Desktop, puis relancez.'; exit 1 }

$java = Join-Path $Agent 'java\bin\java.exe'
if (-not (Test-Path $java)) {
    Write-Step 'Téléchargement de Java 21 (50 Mo)...'
    $archive = Join-Path $Agent 'java.zip'
    New-Item -ItemType Directory -Force $Agent | Out-Null
    curl.exe -sSfL -o $archive "https://github.com/adoptium/temurin21-binaries/releases/download/$JavaRelease"
    if ($LASTEXITCODE -or (Get-FileHash $archive).Hash -ne $JavaHash) { Write-Problem 'le fichier de Java est incomplet : relancez.'; exit 1 }
    Expand-Archive $archive (Join-Path $Agent 'unpacked') -Force
    Move-Item (Get-ChildItem (Join-Path $Agent 'unpacked')).FullName (Join-Path $Agent 'java')
    Remove-Item $archive, (Join-Path $Agent 'unpacked')
}

Write-Step 'Jenkins (la première fois, quelques minutes)...'
if (-not (Test-Command { docker compose --profile jenkins up -d --build --wait --wait-timeout 240 jenkins })) {
    Write-Problem 'Jenkins ne démarre pas. Son message : docker compose logs jenkins'
    exit 1
}

# the agent proves who it is with a secret that Jenkins only gives to a known user
$login = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("admin:$($line.Matches[0].Groups[1].Value)"))
$headers = @{ Authorization = "Basic $login" }
if ((Invoke-RestMethod "$Address/computer/windows/api/json" -Headers $headers).offline) {
    Write-Step 'Agent Windows...'
    $answer = Invoke-WebRequest "$Address/computer/windows/jenkins-agent.jnlp" -Headers $headers -UseBasicParsing
    $text = if ($answer.Content -is [byte[]]) { [Text.Encoding]::UTF8.GetString($answer.Content) } else { $answer.Content }
    [IO.File]::WriteAllText("$Agent\secret", ([xml]$text).jnlp.'application-desc'.argument[0])
    Invoke-WebRequest "$Address/jnlpJars/agent.jar" -OutFile "$Agent\agent.jar" -UseBasicParsing
    $arguments = "-jar `"$Agent\agent.jar`" -url $Address/ -name windows -secret `"@$Agent\secret`" -webSocket -workDir `"$Agent`""
    $process = Start-Process $java -ArgumentList $arguments -WindowStyle Minimized -PassThru
    [IO.File]::WriteAllText("$Agent\agent.pid", $process.Id)
    $limit = (Get-Date).AddSeconds(60)
    while ((Invoke-RestMethod "$Address/computer/windows/api/json" -Headers $headers).offline) {
        if ((Get-Date) -gt $limit) { Write-Problem "l'agent ne se connecte pas : regardez sa fenêtre."; exit 1 }
        Start-Sleep 2
    }
}
Write-Host "`nJenkins est prêt : $Address (utilisateur admin). Pour l'arrêter : jenkins\stop.ps1`n" -ForegroundColor Green
