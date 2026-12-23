param([switch]$FunctionsOnly)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Net.Http
$model = "qwen4-35b-a3b-custom-nvfp4"
$cfg = Get-ChildItem "$HOME\.strata\data\native-instances\*.json" |
  Sort-Object LastWriteTime -Descending |
  ForEach-Object { Get-Content $_.FullName -Raw -Encoding UTF8 | ConvertFrom-Json } |
  Where-Object { $_.model_name -eq $model -and $_.port -eq 18500 -and $_.api_key } |
  Select-Object -First 1
if (!$cfg) { throw "No NVFP4 Custom instance on port 18500." }
$key = $cfg.api_key
$url = "http://127.0.0.1:$($cfg.port)/v1/chat/completions"

$client = [System.Net.Http.HttpClient]::new()
$client.Timeout = [TimeSpan]::FromMinutes(15)
$client.DefaultRequestHeaders.TryAddWithoutValidation("Authorization", "Bearer $key") | Out-Null

function Invoke-NonStream {
  param($messages, [int]$maxTokens)
  $body = @{ model = $model; messages = $messages; max_tokens = $maxTokens; temperature = 0; stream = $false } | ConvertTo-Json -Depth 5
  $content = [System.Net.Http.StringContent]::new($body, [System.Text.Encoding]::UTF8, "application/json")
  $sw = [System.Diagnostics.Stopwatch]::StartNew()
  $resp = $client.PostAsync($url, $content).GetAwaiter().GetResult()
  $txt = $resp.Content.ReadAsStringAsync().GetAwaiter().GetResult()
  $sw.Stop()
  if (-not $resp.IsSuccessStatusCode) { throw "HTTP $([int]$resp.StatusCode): $txt" }
  $json = $txt | ConvertFrom-Json
  $ct = $json.usage.completion_tokens
  [pscustomobject]@{
    Wall = $sw.Elapsed.TotalSeconds; CompletionTokens = $ct
    PromptTokens = $json.usage.prompt_tokens
    TokPerSec = if ($ct -gt 0) { $ct / $sw.Elapsed.TotalSeconds } else { 0 }
  }
}

function Invoke-Stream {
  param($messages, [int]$maxTokens)
  $body = @{ model = $model; messages = $messages; max_tokens = $maxTokens; temperature = 0; stream = $true; stream_options = @{ include_usage = $true } } | ConvertTo-Json -Depth 5
  $req = [System.Net.Http.HttpRequestMessage]::new([System.Net.Http.HttpMethod]::Post, $url)
  $req.Content = [System.Net.Http.StringContent]::new($body, [System.Text.Encoding]::UTF8, "application/json")
  $reader = $resp = $ttft = $visible = $lastChunk = $usage = $null
  $chunks = 0
  $done = $false
  $eventData = [System.Collections.Generic.List[string]]::new()
  try {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $resp = $client.SendAsync($req, [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead).GetAwaiter().GetResult()
    if (-not $resp.IsSuccessStatusCode) { throw "HTTP $([int]$resp.StatusCode)" }
    $reader = [System.IO.StreamReader]::new($resp.Content.ReadAsStreamAsync().GetAwaiter().GetResult())
    while ($true) {
      # HttpClient.Timeout only covers headers with ResponseHeadersRead.
      $remaining = $client.Timeout - $sw.Elapsed
      if ($remaining.TotalMilliseconds -le 0) { throw "Streaming timed out" }
      $read = $reader.ReadLineAsync()
      if (!$read.Wait($remaining)) { throw "Streaming timed out" }
      $line = $read.GetAwaiter().GetResult()
      if ($null -eq $line) { break }
      if ($line.StartsWith('data:')) { $eventData.Add($line.Substring(5).TrimStart()); continue }
      if ($line.Length -or !$eventData.Count) { continue }
      $t = $sw.Elapsed.TotalSeconds
      $data = $eventData -join [char]10
      $eventData.Clear()
      if ($data.Trim() -eq '[DONE]') { $done = $true; break }
      $o = $data | ConvertFrom-Json -ErrorAction Stop
      if ($o.error) { throw "Strata returned an SSE error" }
      if ($null -ne $o.usage) { $usage = $o.usage }
      if (!$o.choices.Count) { continue }
      $delta = $o.choices[0].delta
      if ($delta.content.Length -and $null -eq $visible) { $visible = $t }
      if ($delta.content.Length -or $delta.reasoning_content.Length -or $delta.reasoning.Length) {
        if ($null -eq $ttft) { $ttft = $t }
        $lastChunk = $t
        $chunks++
      }
    }
    $sw.Stop()
    if (!$done -or !$chunks) { throw "Incomplete or empty SSE response" }
    $ct = $usage.completion_tokens
    [pscustomobject]@{
      TTFT = $ttft; FirstVisible = $visible; LastChunk = $lastChunk; Total = $sw.Elapsed.TotalSeconds
      Chunks = $chunks; CompletionTokens = $ct; PromptTokens = $usage.prompt_tokens
      Cached = $usage.prompt_tokens_details.cached_tokens
      ReasoningTokens = $usage.completion_tokens_details.reasoning_tokens
      Decode = if ($ct -gt 1 -and $lastChunk -gt $ttft) { ($ct - 1) / ($lastChunk - $ttft) } else { $null }
      Overall = if ($ct -gt 0) { $ct / $sw.Elapsed.TotalSeconds } else { $null }
    }
  } finally {
    if ($reader) { $reader.Dispose() }
    if ($resp) { $resp.Dispose() }
    $req.Dispose()
  }
}

if ($FunctionsOnly) { return }
# --- Warmup ---
Write-Host "--- warmup ---"
$w = Invoke-NonStream @(@{ role = "user"; content = "Say OK." }) 8
"warmup ok: tokens=$($w.CompletionTokens) wall=$([math]::Round($w.Wall,3))s"

# --- A: Decode speed, output dai ---
Write-Host ""
Write-Host "=== A: Toc do toan trinh (512 token, non-streaming, 3 lan) ==="
$decodeMsg = @(@{ role = "user"; content = "Write a detailed 400-word explanation of how photosynthesis works. Plain prose, no headings." })
foreach ($i in 1..3) {
  $r = Invoke-NonStream $decodeMsg 512
  "Run ${i}: wall=$([math]::Round($r.Wall,2))s  tokens=$($r.CompletionTokens)  => $([math]::Round($r.TokPerSec,1)) tok/s"
}

# --- B: Prefill, prompt ~8K token, max_tokens=1 ---
Write-Host ""
Write-Host "=== B: Uoc tinh prefill (prompt ~6.4K token, max_tokens=1, 2 lan) ==="
$para = "The quick brown fox jumps over the lazy dog. Benchmarking language models requires careful measurement of time to first token and sustained decode throughput. This long prompt exists only to exercise the prefill stage of the inference engine so that we can estimate prompt processing speed on this hardware. Each repetition adds a few hundred characters of filler text."
foreach ($i in 1..2) {
  $rand = [guid]::NewGuid().ToString("N").Substring(0, 8)
  $longMsg = @(@{ role = "user"; content = "[$rand] " + ($para * 100) + "`nReply with the single word: OK" })
  $r = Invoke-NonStream $longMsg 1
  $prefill = if ($r.Wall -gt 0) { $r.PromptTokens / $r.Wall } else { 0 }
  "Run ${i}: prompt_tokens=$($r.PromptTokens)  wall=$([math]::Round($r.Wall,3))s  => prefill ~$([math]::Round($prefill,0)) tok/s"
}

# --- C: Streaming thuc te (TTFT + decode khi sinh nhieu token) ---
Write-Host ""
Write-Host "=== C: Streaming (384 token x 2, 1024 token x 2) ==="
$streamMsg = @(@{ role = "user"; content = "Write a detailed 300-word explanation of how a car engine works. Plain prose, no headings." })
function Format-Metric($value, $digits) {
  if ($null -eq $value) { return 'n/a' }
  return [math]::Round([double]$value, $digits)
}
$results = foreach ($limit in 384,1024) {
  foreach ($i in 1..2) {
    $r = Invoke-Stream $streamMsg $limit
    Write-Host "Run $i max=$limit TTFT=$(Format-Metric $r.TTFT 3)s visible=$(Format-Metric $r.FirstVisible 3) last=$(Format-Metric $r.LastChunk 3)s total=$(Format-Metric $r.Total 3)s chunks=$($r.Chunks) tokens=$($r.CompletionTokens) reasoning=$($r.ReasoningTokens) cached=$($r.Cached) decode=$(Format-Metric $r.Decode 1) overall=$(Format-Metric $r.Overall 1) tok/s"
    $r | Add-Member -NotePropertyMembers @{ MaxTokens=$limit; Run=$i } -PassThru
  }
}
$path = Join-Path $PSScriptRoot ("stream-results-{0}.json" -f (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
@{model=$model; drafting=$cfg.drafting; runs=$results} | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 $path
$client.Dispose()
Write-Host "Saved $path"

Write-Host ""
Write-Host "=== Done ==="
