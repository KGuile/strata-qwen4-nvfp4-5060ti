$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\bench_nvfp4_v2.ps1" -FunctionsOnly
$path = Join-Path $PSScriptRoot ("stream-cache-1024-{0}.json" -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
$report = [ordered]@{model=$model; drafting=$cfg.drafting; effort=$cfg.effort; limit=1024; runs=@()}
try {
  $null = Invoke-Stream @(@{role='user';content='Count from one to fifty.'}) 64
  foreach ($i in 1..3) {
    $id = [guid]::NewGuid().ToString('N').Substring(0,8)
    $msg = @(@{role='user';content="[$id] Write a detailed 1500-word explanation of how a car engine works. Plain prose, no headings."})
    foreach ($mode in 'cold','cached') {
      $r = Invoke-Stream $msg 1024
      $r | Add-Member -NotePropertyMembers @{Pair=$i; Mode=$mode; PromptId=$id}
      $report.runs += $r
      $report | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 $path
      Write-Host "$i $mode prompt=$($r.PromptTokens) cached=$($r.Cached) output=$($r.CompletionTokens) TTFT=$($r.TTFT) visible=$($r.FirstVisible) decode=$($r.Decode)"
      if ($null -eq $r.Cached -or (($r.Cached -gt 0) -ne ($mode -eq 'cached'))) { throw "Unexpected cache status: $path" }
    }
  }
  Write-Host $path
} finally { $client.Dispose() }
