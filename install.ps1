# ponb installer for Windows
# Usage: irm https://raw.githubusercontent.com/arvenik/ponb/master/install.ps1 | iex
# Optional env vars:
#   PONB_DIR       - install folder (default: %USERPROFILE%\ponb)
#   PONB_NO_MODEL=1 - skip downloading the default model
#   PONB_NO_PATH=1  - do not modify user PATH

$ErrorActionPreference = "Stop"
$repo = "https://raw.githubusercontent.com/arvenik/ponb/master"
if ($env:PONB_DIR) { $dir = $env:PONB_DIR } else { $dir = Join-Path $env:USERPROFILE "ponb" }
$skipModel = ($env:PONB_NO_MODEL -eq "1")
$llamaUrl = "https://github.com/ggml-org/llama.cpp/releases/download/b13378/llama-b13378-bin-win-vulkan-x64.zip"
$modelName = "Qwen3-4B-Instruct-2507-Q4_K_M.gguf"
$modelUrl = "https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/main/$modelName"

Write-Host ""
Write-Host "  ponb - local AI assistant and coder"
Write-Host "  install folder: $dir"
Write-Host ""

$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host "[!] Python not found."
    Write-Host "    Install Python 3.10+ from https://www.python.org/downloads/ (check 'Add python.exe to PATH'),"
    Write-Host "    then run this command again."
    return
}
$pyver = & python --version 2>&1
Write-Host "[ok] $pyver"

New-Item -ItemType Directory -Force -Path $dir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $dir "models") | Out-Null

$files = @("ponb.py", "ponb_app.py", "ponb_video.py", "geo_lib.py", "slang_lib.py", "slang.json",
           "model.py", "generate.py", "ponb.cmd", "geo_keys.example.json", "README.md")
foreach ($f in $files) {
    Invoke-WebRequest -Uri "$repo/$f" -OutFile (Join-Path $dir $f) -UseBasicParsing
}
Write-Host "[ok] ponb files downloaded ($($files.Count))"

$llama = Join-Path $dir "llama\llama-server.exe"
if (Test-Path $llama) {
    Write-Host "[ok] llama-server already present"
} else {
    $found = $null
    foreach ($c in @((Join-Path $env:LOCALAPPDATA "AceFoxAI\llama\llama-server.exe"),
                     (Join-Path $env:USERPROFILE "AceFoxAI\llama\llama-server.exe"))) {
        if (Test-Path $c) { $found = $c; break }
    }
    if ($found) {
        Write-Host "[ok] llama-server found: $found"
    } else {
        Write-Host "[..] downloading llama.cpp (Vulkan build, ~29 MB)..."
        $zip = Join-Path $dir "llama.zip"
        Invoke-WebRequest -Uri $llamaUrl -OutFile $zip -UseBasicParsing
        $llamaDir = Join-Path $dir "llama"
        New-Item -ItemType Directory -Force -Path $llamaDir | Out-Null
        Expand-Archive -Path $zip -DestinationPath $llamaDir -Force
        Remove-Item $zip -Force -ErrorAction SilentlyContinue
        if (Test-Path $llama) { Write-Host "[ok] llama.cpp installed" }
        else { Write-Host "[!] llama-server.exe not found after unpack. Check $llamaDir manually." }
    }
}

$model = Join-Path $dir "models\$modelName"
if ($skipModel) {
    Write-Host "[..] model download skipped (PONB_NO_MODEL=1). Later run: ponb pull qwen3-4b"
} elseif (Test-Path $model) {
    Write-Host "[ok] model already present"
} else {
    Write-Host "[..] downloading $modelName (~2.4 GB)..."
    try {
        Start-BitsTransfer -Source $modelUrl -Destination $model -DisplayName "ponb model"
    } catch {
        Write-Host "[..] BITS failed, downloading via HTTP..."
        Invoke-WebRequest -Uri $modelUrl -OutFile $model -UseBasicParsing
    }
    Write-Host "[ok] model downloaded"
}

if ($env:PONB_NO_PATH -ne "1") {
    $up = [Environment]::GetEnvironmentVariable("Path", "User")
    if ($up -notlike "*$dir*") {
        [Environment]::SetEnvironmentVariable("Path", ($up.TrimEnd(";") + ";" + $dir), "User")
        Write-Host "[ok] added to user PATH: $dir"
    } else {
        Write-Host "[ok] PATH already contains $dir"
    }
    $env:Path = "$dir;$env:Path"
}

Write-Host ""
Write-Host "Done! Try in a NEW terminal:"
Write-Host '  ponb "hello, who are you?"'
Write-Host '  ponb code "write a python function to reverse a string"'
Write-Host '  ponb help'
Write-Host ""
