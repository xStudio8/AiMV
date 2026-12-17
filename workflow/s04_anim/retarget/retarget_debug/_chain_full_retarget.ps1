# 全量重定向接力: 等标准层跑完, 再跑 FBX 模型层。
# 人工清理: 本文件与 *.log 属临时探针, 任务结束后由用户手动删除。
$ErrorActionPreference = "Continue"
$root = "D:\Project\VirtualStudio"
$logDir = Join-Path $root "Saved\MV\Log\20261104"
$exe = "D:\Unreal\UE_5.8\Engine\Binaries\Win64\UnrealEditor-Cmd.exe"
$proj = "D:/Project/VirtualStudio/VirtualStudio.uproject"
$waitPid = 14972
$status = Join-Path $logDir "_chain_status.txt"

function Note($msg) {
    Add-Content -Path $status -Value ("[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $msg)
}

Set-Content -Path $status -Value "chain started"
Note "waiting for layer1 PID $waitPid"
while (Get-Process -Id $waitPid -ErrorAction SilentlyContinue) {
    Start-Sleep -Seconds 20
}
Note "layer1 process exited"
$rep = Join-Path $logDir "_retarget_gasp_out.txt"
if (-not (Select-String -Path $rep -Pattern "\[verify\].*moving=[1-9]" -Quiet)) {
    Note "ABORT: layer1 verify failed, check $rep"
    exit 1
}
Note "layer1 verify OK; starting layer2"

$env:RTG_TO_FBX_FULL = "1"
$env:RTG_TO_FBX_CHUNK = "100"
$args = @($proj, "-run=pythonscript",
          "-script=D:/Project/VirtualStudio/Scripts/MV/workflow/s04_anim/retarget_to_fbx_model.py",
          "-nullrhi", "-unattended", "-nopause", "-nosplash")
$p = Start-Process -FilePath $exe -ArgumentList $args -PassThru -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $logDir "_gasp_to_fbx_full_run.log") `
    -RedirectStandardError (Join-Path $logDir "_gasp_to_fbx_full_run.err")
Note "layer2 PID $($p.Id)"
while (Get-Process -Id $p.Id -ErrorAction SilentlyContinue) {
    Start-Sleep -Seconds 20
}
Note "layer2 process exited; check RTGToFBX_result.txt"
