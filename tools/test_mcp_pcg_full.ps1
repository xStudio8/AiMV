$port = 8000
$ed = "$root\..\..\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
$proj = "$root\VirtualStudio.uproject"
$client = "$root\Scripts\MV\mcp_client_test.py"
$py = if (Get-Command python -ErrorAction SilentlyContinue) { "python" } else { "py" }
$out = (& $py "$root\Scripts\MV\mv_log.py" mcp_test_result.txt).Trim()
if (Test-Path $out) { Remove-Item $out }
for ($attempt=1; $attempt -le 3; $attempt++) {
    # 完整编辑器 headless 模式(不渲染, 但保留编辑器子系统), 不传 -run 以免变成 commandlet
    $p = Start-Process -FilePath $ed -ArgumentList "$proj -ModelContextProtocolStartServer -nullrhi -unattended -nopause -log" -PassThru
    Write-Host "launch attempt ${attempt} PID=$($p.Id), waiting 50s for editor+tools"
    Start-Sleep -Seconds 50
    if ($p.HasExited) { Write-Host "editor exited early, retry"; continue }
    & $py $client
    Start-Sleep -Seconds 2
    if (Test-Path $out) {
        Write-Host "=== MCP TEST RESULT (full editor) ==="
        Get-Content $out -Encoding UTF8
        break
    }
    Write-Host "attempt ${attempt}: no result, killing and retrying"
    Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
}
