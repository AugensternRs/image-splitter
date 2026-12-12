param(
    # 仓库根目录（含 image_splitter_gui.py 与 app.ico）。默认按脚本位置推导，也可显式指定。
    [string]$Repo = (Split-Path -Parent (Split-Path -Parent $PSCommandPath))
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$Share   = $Repo
$Work    = "C:\winbuild"
$Src     = Join-Path $Work "src"
$PyDir   = Join-Path $Work "py"
$PyExe   = Join-Path $PyDir "python.exe"
$Log     = Join-Path $Work "build_log.txt"
$LogOut  = Join-Path $Share "winbuild\build_log.txt"
$OutDir  = Join-Path $Share "winbuild\dist"
$OutExe  = Join-Path $OutDir "ImageSplit.exe"
$Icon    = Join-Path $Src "app.ico"
$PyUrl   = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe"
$Inst    = Join-Path $Work "python-installer.exe"

New-Item -ItemType Directory -Force -Path $Work, $Src, $OutDir | Out-Null
Set-Content -Path $Log -Value "build start: $(Get-Date -Format o)" -Encoding UTF8

function Log([string]$msg) {
    Write-Host $msg
    Add-Content -Path $Log -Value $msg -Encoding UTF8
}
function Stage([string]$msg) { Log ""; Log "==== $msg ====" }

try {
    Stage "0. 环境信息"
    Log ("OS: " + (Get-CimInstance Win32_OperatingSystem).Caption + " " + [Environment]::OSVersion.Version)
    Log ("Arch: " + $env:PROCESSOR_ARCHITECTURE)
    Log ("User: " + [Environment]::UserName)

    Stage "1. 下载 Python 3.12.10 (x64)"
    if (-not (Test-Path $Inst)) {
        Invoke-WebRequest -Uri $PyUrl -OutFile $Inst -UseBasicParsing
    }
    Log ("installer size: " + ((Get-Item $Inst).Length / 1MB).ToString("N1") + " MB")

    Stage "2. 静默安装 Python 到 C:\winbuild\py"
    if (-not (Test-Path $PyExe)) {
        $pyArgs = @(
            "/quiet", "InstallAllUsers=0", "PrependPath=0", "Include_test=0",
            "Include_doc=0", "Include_launcher=0", "Include_pip=1", "Include_tcltk=1",
            "Shortcuts=0", "TargetDir=$PyDir"
        )
        $p = Start-Process -FilePath $Inst -ArgumentList $pyArgs -Wait -PassThru
        Log ("installer exit code: " + $p.ExitCode)
    } else { Log "already installed" }
    if (-not (Test-Path $PyExe)) { throw "Python 未安装成功：$PyExe 不存在" }
    & $PyExe -c "import sys; print('python', sys.version, sys.executable)"
    & $PyExe -c "import tkinter; print('tkinter', tkinter.TkVersion)"

    Stage "3. 安装 Pillow 与 PyInstaller"
    & $PyExe -m pip install --disable-pip-version-check --quiet --upgrade pip
    $ok = $false
    try {
        & $PyExe -m pip install --disable-pip-version-check --quiet pillow pyinstaller tkinterdnd2
        if ($LASTEXITCODE -eq 0) { $ok = $true }
    } catch { Log ("默认源失败: " + $_.Exception.Message) }
    if (-not $ok) {
        Log "改用清华镜像重试..."
        & $PyExe -m pip install --disable-pip-version-check --quiet -i https://pypi.tuna.tsinghua.edu.cn/simple pillow pyinstaller tkinterdnd2
        if ($LASTEXITCODE -ne 0) { throw "pip 安装失败" }
    }
    & $PyExe -m pip list --disable-pip-version-check | Select-String -Pattern "pillow|pyinstaller|tkinterdnd2"

    Stage "4. 复制源码"
    Copy-Item (Join-Path $Share "image_splitter_gui.py") $Src -Force
    Copy-Item (Join-Path $Share "app.ico") $Src -Force
    Get-ChildItem $Src -File | ForEach-Object { Log ("  " + $_.Name + "  " + $_.Length + " bytes") }

    Stage "5. PyInstaller 打包"
    Push-Location $Src
    try {
        & $PyExe -m PyInstaller --noconfirm --clean --onefile --windowed `
            --name ImageSplit --icon $Icon --collect-all tkinterdnd2 `
            --workpath build --distpath dist --specpath build image_splitter_gui.py
        if ($LASTEXITCODE -ne 0) { throw "PyInstaller 失败，退出码 $LASTEXITCODE" }
    } finally { Pop-Location }

    $built = Join-Path $Src "dist\ImageSplit.exe"
    if (-not (Test-Path $built)) { throw "未生成 exe" }

    Stage "6. 复制产物回共享目录"
    Remove-Item $OutExe -Force -ErrorAction SilentlyContinue
    Copy-Item $built $OutExe -Force
    $h = (Get-FileHash $OutExe -Algorithm SHA256).Hash
    Log ("exe: " + $OutExe)
    Log ("size: " + ((Get-Item $OutExe).Length / 1MB).ToString("N2") + " MB")
    Log ("sha256: " + $h)
    $sig = (Get-AuthenticodeSignature $OutExe)
    Log ("signature: " + $sig.Status)
    Set-Content -Path (Join-Path $Share "winbuild\BUILD_OK.txt") -Encoding UTF8 -Value @"
stage=ok
exe=$OutExe
size_bytes=$((Get-Item $OutExe).Length)
sha256=$h
user=$([Environment]::UserName)
"@
    Stage "完成"
}
catch {
    Log ("ERROR: " + $_.Exception.Message)
    Log ($_.ScriptStackTrace)
    Set-Content -Path (Join-Path $Share "winbuild\BUILD_FAILED.txt") -Encoding UTF8 -Value $_.Exception.Message
    exit 1
}
finally {
    try { Copy-Item $Log $LogOut -Force } catch { Write-Host ("log copy failed: " + $_.Exception.Message) }
}
