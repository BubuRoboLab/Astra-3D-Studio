[CmdletBinding()]
param(
    [ValidateSet('All','GUI','COLMAP','GS','Weights','Check','Sources')]
    [string]$Stage='All',
    [string]$Toolkit=$env:CUDA_PATH,
    [string]$Channel='https://repo.anaconda.com/pkgs/main',
    [switch]$KnnMirror,
    [switch]$Plan
)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$src=Join-Path $root 'gaussian-splatting'
$pin='2eee0e26d2d5fd00ec462df47752223952f6bf4e'
function Invoke-Checked([string]$exe,[string[]]$arguments) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) {throw "Failed ($LASTEXITCODE): $exe $arguments"}
}
function Assert-Source([string]$folder,[string]$revision,[string]$entry) {
    $head=git -C $folder rev-parse HEAD
    if ($LASTEXITCODE -ne 0 -or $head -ne $revision) {throw "Unexpected revision in $folder. Expected $revision"}
    git -C $folder diff --quiet --ignore-submodules=all HEAD --
    if ($LASTEXITCODE -ne 0 -or !(Test-Path -LiteralPath (Join-Path $folder $entry))) {
        throw "Incomplete or modified source in $folder. Preserve any local edits and retry in a fresh clone."
    }
}
function Install-Stage([string]$folder,[string]$requirements) {
    $prefix=Join-Path $root $folder
    $python=Join-Path $prefix 'python.exe'
    if (!(Test-Path -LiteralPath $python)) {
        if (Test-Path -LiteralPath $prefix) {throw "Existing folder without python.exe: $prefix"}
        Invoke-Checked 'conda' @('create','--yes','--override-channels','-c',$Channel,'--prefix',$prefix,'python=3.10','pip')
    }
    if (!(Test-Path -LiteralPath "$prefix\conda-meta")) {throw "Expected a dedicated Conda prefix: $prefix"}
    $env:Path="$prefix;$prefix\Library\bin;$prefix\Scripts;$originalPath"
    Invoke-Checked $python @('-c','import sys; assert sys.version_info[:2]==(3,10) and sys.maxsize>2**32')
    Invoke-Checked $python @('-m','pip','install','-r',"$root\requirements\$requirements.txt")
}
if ($Plan) {
    Write-Output "Channel $Channel / Root $root / Stage $Stage / GraphDeco $pin"
    Write-Output "Conda Python 3.10 x64 / .env GUI / .sfm COLMAP / .gs CUDA / Toolkit $Toolkit"
    Write-Output 'Sources checks out pinned repositories only. GS requires CUDA Toolkit 11.8.'
    Write-Output 'All installs the three environments and builds CUDA extensions. Weights are a separate download.'
    return
}
$originalPath=$env:Path
$env:PYTHONNOUSERSITE='1'
$env:PYTHONUTF8='1'
$env:PYTHONPATH=''
$env:PYTHONDONTWRITEBYTECODE='1'
Push-Location -LiteralPath $root
try {
    if ($Stage -in 'All','GUI') {Install-Stage '.env' 'gui'}
    if ($Stage -in 'All','COLMAP') {Install-Stage '.sfm' 'colmap'}
    if ($Stage -in 'All','GS') {
        if (!$Toolkit -or !(Test-Path -LiteralPath "$Toolkit\bin\nvcc.exe")) {throw 'Point -Toolkit to the CUDA 11.8 Toolkit root.'}
        if (!(Get-Command cl.exe -ErrorAction SilentlyContinue)) {throw 'Run in a Visual Studio x64 developer shell with C++ tools.'}
        $nvccVersion = & "$Toolkit\bin\nvcc.exe" --version
        if ($LASTEXITCODE -ne 0 -or ($nvccVersion -join ' ') -notmatch 'release 11\.8\b') {
            throw 'Expected CUDA Toolkit 11.8. Check -Toolkit and nvcc --version.'
        }
    }
    if ($Stage -in 'All','GS','Sources') {
        if (!(Test-Path -LiteralPath "$src\.git")) {
            Invoke-Checked 'git' @('submodule','update','--init','--','gaussian-splatting')
        }
        Assert-Source $src $pin 'train.py'
        $gitArgs=@('-C',$src)
        if ($KnnMirror) {
            Write-Output 'Using the optional GitLab.com uoaf/simple-knn fork for this command only.'
            $gitArgs+=@('-c','url.https://gitlab.com/uoaf/simple-knn.git.insteadOf=https://gitlab.inria.fr/bkerbl/simple-knn.git')
        }
        try {
            Invoke-Checked 'git' ($gitArgs+@('submodule','update','--init','--','submodules/simple-knn'))
        } catch {
            if ($KnnMirror) {throw}
            throw 'Could not fetch simple-knn. Check network access or see docs/INSTALL.md for Setup.cmd -Stage Sources -KnnMirror.'
        }
        Assert-Source "$src\submodules\simple-knn" '44f764299fa305faf6ec5ebd99939e0508331503' 'setup.py'
        $raster="$src\submodules\diff-gaussian-rasterization"
        Invoke-Checked 'git' @('-C',$src,'submodule','update','--init','--','submodules/diff-gaussian-rasterization')
        Assert-Source $raster '59f5f77e3ddbac3ed9db93ec2cfe99ed6c5d121d' 'setup.py'
        Invoke-Checked 'git' @('-C',$raster,'submodule','update','--init','--','third_party/glm')
        Assert-Source "$raster\third_party\glm" '5c46b9c07008ae65cb81ab79cd677ecc1934b903' 'glm/glm.hpp'
        Write-Output 'Verified GraphDeco, simple-knn, rasterizer and GLM.'
    }
    if ($Stage -in 'All','GS') {
        Install-Stage '.gs' 'gaussian'
        $py=Join-Path $root '.gs\python.exe'
        Invoke-Checked $py @('-m','pip','install','--extra-index-url','https://download.pytorch.org/whl/cu113','-r','requirements/torch.txt')
        $env:CUDA_HOME=$Toolkit
        $env:CUDA_PATH=$Toolkit
        $env:Path="$Toolkit\bin;$env:Path"
        $env:DISTUTILS_USE_SDK='1'
        $env:VSLANG='1033'
        $env:MAX_JOBS='3'
        $env:NVCC_PREPEND_FLAGS='-Xcompiler=/wd4819'
        Invoke-Checked $py @('-c','import torch; assert torch.cuda.is_available(),torch.__version__')
        foreach ($ext in 'simple-knn','diff-gaussian-rasterization') {
            Push-Location -LiteralPath "$src\submodules\$ext"
            try {Invoke-Checked $py @('setup.py','build_ext','--inplace')} finally {Pop-Location}
        }
    }
    if ($Stage -eq 'Weights') {
        Invoke-Checked "$root\.env\python.exe" @('scripts/weights.py','--download')
    }
    if ($Stage -in 'Check','All') {
        Invoke-Checked "$root\.env\python.exe" @('scripts/check_environment.py')
    }
} finally {
    $env:Path=$originalPath
    Pop-Location
}
