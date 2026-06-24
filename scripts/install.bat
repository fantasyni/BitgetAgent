@echo off
setlocal EnableExtensions EnableDelayedExpansion

REM BitgetAgent Windows installer (self-contained CMD).
REM Usage:
REM   curl -fsSL https://vixues.com.cn/install.bat -o install.bat && install.bat
REM   scripts\install.bat
REM Optional environment (same as install.sh):
REM   BITGETAGENT_GIT_URL BITGETAGENT_CLONE_DIR BITGETAGENT_REF BITGETAGENT_SKIP_START
REM   BITGETAGENT_DRY_RUN BITGETAGENT_RUN_CHECK BITGETAGENT_SKIP_INIT BITGETAGENT_INSTALL_RETRIES
REM   UV_SYNC_EXTRAS UV_INDEX_URL UV_VENV_CLEAR
REM Clones or uses a local tree, checks git / Node / uv, then runs ./start.sh via Git Bash.

if not defined BITGETAGENT_GIT_URL set "BITGETAGENT_GIT_URL=https://github.com/vixues/BitgetAgent.git"
if not defined BITGETAGENT_CLONE_DIR set "BITGETAGENT_CLONE_DIR=%USERPROFILE%\bitgetagent-desktop"
if not defined BITGETAGENT_REF set "BITGETAGENT_REF=main"
if not defined UV_SYNC_EXTRAS set "UV_SYNC_EXTRAS=dev browser"
if not defined UV_VENV_CLEAR set "UV_VENV_CLEAR=1"
if not defined BITGETAGENT_SKIP_START set "BITGETAGENT_SKIP_START=0"
if not defined BITGETAGENT_DRY_RUN set "BITGETAGENT_DRY_RUN=0"
if not defined BITGETAGENT_RUN_CHECK set "BITGETAGENT_RUN_CHECK=1"
if not defined BITGETAGENT_SKIP_INIT set "BITGETAGENT_SKIP_INIT=0"
if not defined BITGETAGENT_INSTALL_RETRIES set "BITGETAGENT_INSTALL_RETRIES=3"

set "FLAG_SKIPSTART=0"
set "FLAG_DRYRUN=0"
set "FLAG_NOCHECK=0"
set "FLAG_FROMSOURCE=0"
set "FLAG_SKIPINIT=0"

:argloop
if "%~1"=="" goto argdone
if /i "%~1"=="-Help" goto :help
if /i "%~1"=="/?" goto :help
if /i "%~1"=="--help" goto :help
if /i "%~1"=="-SkipStart" set "FLAG_SKIPSTART=1" & shift & goto :argloop
if /i "%~1"=="-SkipInit" set "FLAG_SKIPINIT=1" & shift & goto :argloop
if /i "%~1"=="-DryRun" set "FLAG_DRYRUN=1" & shift & goto :argloop
if /i "%~1"=="-NoCheck" set "FLAG_NOCHECK=1" & shift & goto :argloop
if /i "%~1"=="-FromSource" (
  set "FLAG_FROMSOURCE=1"
  if "%~2"=="" (
    echo [bitgetagent] -FromSource requires a path 1>&2
    exit /b 1
  )
  set "BITGETAGENT_CLONE_DIR=%~2"
  shift & shift
  goto :argloop
)
if /i "%~1"=="-GitUrl" (
  if "%~2"=="" ( echo [bitgetagent] -GitUrl requires a value 1>&2 & exit /b 1 )
  set "BITGETAGENT_GIT_URL=%~2"
  shift & shift
  goto :argloop
)
if /i "%~1"=="-Dir" (
  if "%~2"=="" ( echo [bitgetagent] -Dir requires a path 1>&2 & exit /b 1 )
  set "BITGETAGENT_CLONE_DIR=%~2"
  shift & shift
  goto :argloop
)
if /i "%~1"=="-Ref" (
  if "%~2"=="" ( echo [bitgetagent] -Ref requires a value 1>&2 & exit /b 1 )
  set "BITGETAGENT_REF=%~2"
  shift & shift
  goto :argloop
)
if /i "%~1"=="-Version" (
  if "%~2"=="" ( echo [bitgetagent] -Version requires a value 1>&2 & exit /b 1 )
  set "BITGETAGENT_REF=%~2"
  shift & shift
  goto :argloop
)
if /i "%~1"=="-Extras" (
  if "%~2"=="" ( echo [bitgetagent] -Extras requires a value 1>&2 & exit /b 1 )
  set "UV_SYNC_EXTRAS=%~2"
  shift & shift
  goto :argloop
)
echo [bitgetagent] Unknown option: %~1  (try install.bat /?) 1>&2
exit /b 1

:argdone
if "%BITGETAGENT_SKIP_START%"=="1" set "FLAG_SKIPSTART=1"
if "%BITGETAGENT_DRY_RUN%"=="1" set "FLAG_DRYRUN=1"
if "%BITGETAGENT_RUN_CHECK%"=="0" set "FLAG_NOCHECK=1"
if "%BITGETAGENT_SKIP_INIT%"=="1" set "FLAG_SKIPINIT=1"

if "%FLAG_FROMSOURCE%"=="1" (
  for %%I in ("%BITGETAGENT_CLONE_DIR%") do set "BITGETAGENT_CLONE_DIR=%%~fI"
  if not exist "!BITGETAGENT_CLONE_DIR!\start.sh" (
    echo [bitgetagent] start.sh not found in: !BITGETAGENT_CLONE_DIR! 1>&2
    exit /b 1
  )
) else (
  for %%I in ("%BITGETAGENT_CLONE_DIR%") do set "BITGETAGENT_CLONE_DIR=%%~fI"
)

where git >nul 2>nul || (
  echo [bitgetagent] Git is required: https://git-scm.com/download/win 1>&2
  exit /b 1
)

where node >nul 2>nul || (
  echo [bitgetagent] Node.js 20.19+ or 22.12+ is required: https://nodejs.org/ 1>&2
  exit /b 1
)
where npm >nul 2>nul || (
  echo [bitgetagent] npm is required ^(install Node.js LTS^) 1>&2
  exit /b 1
)
for /f "delims=" %%V in ('node -p "const [M,m]=process.versions.node.split('.').map(Number); Number((M === 20 && m >= 19) || (M === 22 && m >= 12) || M > 22)" 2^>nul') do set "NODE_OK=%%V"
if not "!NODE_OK!"=="1" (
  for /f "delims=" %%N in ('node -v 2^>nul') do set "NODE_VER=%%N"
  echo [bitgetagent] Node.js 20.19+ or 22.12+ required for Vite 7 ^(found !NODE_VER!^) 1>&2
  exit /b 1
)
echo [bitgetagent] Node OK

set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 (
  if exist "%USERPROFILE%\.local\bin\uv.exe" set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)
where uv >nul 2>nul
if errorlevel 1 (
  if exist "%USERPROFILE%\.cargo\bin\uv.exe" set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"
)
where uv >nul 2>nul
if errorlevel 1 (
  if "!FLAG_DRYRUN!"=="1" (
    echo [bitgetagent] [dry-run] would install uv via Astral install script
  ) else (
    echo [bitgetagent] Installing uv...
    powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Invoke-Expression (Invoke-RestMethod -Uri 'https://astral.sh/uv/install.ps1')"
    if errorlevel 1 (
      echo [bitgetagent] uv install failed 1>&2
      exit /b 1
    )
    set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
  )
)
where uv >nul 2>nul
if errorlevel 1 (
  echo [bitgetagent] uv not on PATH. Add %USERPROFILE%\.local\bin to PATH and retry. 1>&2
  exit /b 1
)
echo [bitgetagent] uv OK

if not defined UV_INDEX_URL (
  set "UV_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/"
  curl -fsS --connect-timeout 3 "https://pypi.org/pypi/pip/json" -o nul 2>nul
  if not errorlevel 1 (
    set "UV_INDEX_URL=https://pypi.org/simple/"
    echo [bitgetagent] Using official PyPI index ^(connectivity OK^)
  ) else (
    echo [bitgetagent] Using Aliyun PyPI mirror ^(official index unreachable^)
  )
) else (
  echo [bitgetagent] UV_INDEX_URL already set: !UV_INDEX_URL!
)

echo.
echo [bitgetagent] Target directory: !BITGETAGENT_CLONE_DIR!
echo [bitgetagent] repository: !BITGETAGENT_GIT_URL!
echo [bitgetagent] ref:        !BITGETAGENT_REF!
echo [bitgetagent] PyPI index: !UV_INDEX_URL!
echo.

if "!FLAG_FROMSOURCE!"=="1" (
  echo [bitgetagent] Using local source tree; skipping git clone.
) else if "!FLAG_DRYRUN!"=="1" (
  echo [bitgetagent] [dry-run] would clone/update: !BITGETAGENT_GIT_URL! -^> !BITGETAGENT_CLONE_DIR! @ !BITGETAGENT_REF!
) else (
  if exist "!BITGETAGENT_CLONE_DIR!\.git" (
    echo [bitgetagent] Updating existing repo at !BITGETAGENT_CLONE_DIR! ...
    set "_RETRY_COUNT=0"
    :fetch_retry
    git -C "!BITGETAGENT_CLONE_DIR!" fetch --depth 1 origin "!BITGETAGENT_REF!" 2>nul
    if errorlevel 1 (
      set /a "_RETRY_COUNT+=1"
      if !_RETRY_COUNT! lss !BITGETAGENT_INSTALL_RETRIES! (
        echo [bitgetagent] Fetch attempt !_RETRY_COUNT! failed, retrying...
        timeout /t 2 /nobreak >nul
        goto :fetch_retry
      )
      git -C "!BITGETAGENT_CLONE_DIR!" fetch origin
    )
    git -C "!BITGETAGENT_CLONE_DIR!" checkout "!BITGETAGENT_REF!"
    if errorlevel 1 (
      echo [bitgetagent] git checkout failed for ref: !BITGETAGENT_REF! 1>&2
      exit /b 1
    )
    git -C "!BITGETAGENT_CLONE_DIR!" pull --ff-only 2>nul
  ) else if exist "!BITGETAGENT_CLONE_DIR!" (
    echo [bitgetagent] Path exists and is not a git repo: !BITGETAGENT_CLONE_DIR! 1>&2
    exit /b 1
  ) else (
    echo [bitgetagent] Cloning !BITGETAGENT_GIT_URL! -^> !BITGETAGENT_CLONE_DIR! ^(ref: !BITGETAGENT_REF!^) ...
    set "_RETRY_COUNT=0"
    :clone_retry
    git clone --depth 1 --branch "!BITGETAGENT_REF!" "!BITGETAGENT_GIT_URL!" "!BITGETAGENT_CLONE_DIR!"
    if errorlevel 1 (
      set /a "_RETRY_COUNT+=1"
      if !_RETRY_COUNT! lss !BITGETAGENT_INSTALL_RETRIES! (
        echo [bitgetagent] Clone attempt !_RETRY_COUNT! failed, retrying...
        if exist "!BITGETAGENT_CLONE_DIR!" rmdir /s /q "!BITGETAGENT_CLONE_DIR!" 2>nul
        timeout /t 2 /nobreak >nul
        goto :clone_retry
      )
      echo [bitgetagent] Shallow clone failed; trying full clone ...
      if exist "!BITGETAGENT_CLONE_DIR!" rmdir /s /q "!BITGETAGENT_CLONE_DIR!" 2>nul
      git clone "!BITGETAGENT_GIT_URL!" "!BITGETAGENT_CLONE_DIR!"
      if errorlevel 1 (
        echo [bitgetagent] git clone failed 1>&2
        exit /b 1
      )
      git -C "!BITGETAGENT_CLONE_DIR!" checkout "!BITGETAGENT_REF!"
      if errorlevel 1 (
        echo [bitgetagent] git checkout failed for ref: !BITGETAGENT_REF! 1>&2
        exit /b 1
      )
    )
  )
)

if "!FLAG_DRYRUN!"=="1" (
  echo [bitgetagent] [dry-run] done.
  exit /b 0
)

if not exist "!BITGETAGENT_CLONE_DIR!\start.sh" (
  echo [bitgetagent] start.sh not found in: !BITGETAGENT_CLONE_DIR! 1>&2
  exit /b 1
)

set "BASH_EXE="
if exist "%ProgramFiles%\Git\bin\bash.exe" set "BASH_EXE=%ProgramFiles%\Git\bin\bash.exe"
if not defined BASH_EXE if exist "%ProgramFiles(x86)%\Git\bin\bash.exe" set "BASH_EXE=%ProgramFiles(x86)%\Git\bin\bash.exe"
if not defined BASH_EXE if exist "%LOCALAPPDATA%\Programs\Git\bin\bash.exe" set "BASH_EXE=%LOCALAPPDATA%\Programs\Git\bin\bash.exe"
if not defined BASH_EXE (
  for /f "delims=" %%G in ('where git 2^>nul') do (
    for %%H in ("%%~dpG..") do (
      if exist "%%~fH\bin\bash.exe" set "BASH_EXE=%%~fH\bin\bash.exe"
    )
    goto :bash_search_done
  )
)
:bash_search_done
if not defined BASH_EXE (
  echo [bitgetagent] Git Bash not found. Install Git for Windows. 1>&2
  exit /b 1
)

REM Git Bash cd path: C:\Users\... -> /C/Users/...
set "FD=!BITGETAGENT_CLONE_DIR!"
for %%I in ("!FD!") do set "FD=%%~fI"
set "DRIVE=!FD:~0,1!"
set "REST=!FD:~3!"
set "REST=!REST:\=/!"
set "UNIX_DIR=/!DRIVE!/!REST!"

REM Properly quote UV_SYNC_EXTRAS in the bash export.
set "SAFE_EXTRAS=!UV_SYNC_EXTRAS:'='\''!"
set "SAFE_INDEX=!UV_INDEX_URL:'='\''!"
set "BASH_PREFIX=export UV_SYNC_EXTRAS='!SAFE_EXTRAS!' UV_INDEX_URL='!SAFE_INDEX!' UV_VENV_CLEAR='!UV_VENV_CLEAR!'; "

if not "!FLAG_SKIPINIT!"=="1" (
  if "!FLAG_DRYRUN!"=="0" (
    echo [bitgetagent] Running ./start.sh sync-python and bitget-agent init --defaults ...
    "!BASH_EXE!" -lc "!BASH_PREFIX!cd '!UNIX_DIR!' && { chmod +x start.sh 2>/dev/null || true; ./start.sh sync-python && uv run --directory backend bitget-agent init --defaults; }"
    if errorlevel 1 (
      echo [bitgetagent] sync-python / bitget-agent init failed 1>&2
      exit /b 1
    )
  )
)

if "!FLAG_NOCHECK!"=="0" if "!FLAG_SKIPSTART!"=="0" (
  echo [bitgetagent] Running ./start.sh check ...
  "!BASH_EXE!" -lc "!BASH_PREFIX!cd '!UNIX_DIR!' && { chmod +x start.sh 2>/dev/null || true; ./start.sh check; }"
  if errorlevel 1 (
    echo [bitgetagent] ./start.sh check failed 1>&2
    exit /b 1
  )
)

if "!FLAG_SKIPSTART!"=="1" (
  echo [bitgetagent] Skip start — not launching services.
  echo.
  echo BitgetAgent install finished.
  echo   Directory: !BITGETAGENT_CLONE_DIR!
  echo.
  echo [bitgetagent] Next: cd /d "!BITGETAGENT_CLONE_DIR!" ^& start.sh   ^(via Git Bash: ./start.sh^)
  exit /b 0
)

echo [bitgetagent] Starting BitgetAgent ^(./start.sh all^) ...
"!BASH_EXE!" -lc "!BASH_PREFIX!cd '!UNIX_DIR!' && exec ./start.sh all"
exit /b %ERRORLEVEL%

:help
echo BitgetAgent Windows installer ^(CMD^)
echo.
echo Usage: install.bat [options]
echo   -GitUrl ^<url^>        Git clone URL
echo   -Dir ^<path^>          Install directory ^(default: %%USERPROFILE%%\bitgetagent-desktop^)
echo   -Ref ^<ref^>           Branch or tag ^(default: main^)
echo   -Version ^<ref^>       Same as -Ref
echo   -FromSource ^<path^>   Use existing checkout ^(skips git clone^)
echo   -Extras ^<names^>     uv sync extras ^(default: dev browser^)
echo   -SkipStart            Do not run start.sh
echo   -SkipInit             Skip sync-python + bitget-agent init --defaults
echo   -DryRun               Print planned steps only
echo   -NoCheck              Skip start.sh check
echo   -Help /?
echo.
echo Environment: BITGETAGENT_GIT_URL BITGETAGENT_CLONE_DIR BITGETAGENT_REF BITGETAGENT_SKIP_START
echo   BITGETAGENT_DRY_RUN BITGETAGENT_RUN_CHECK BITGETAGENT_SKIP_INIT BITGETAGENT_INSTALL_RETRIES
echo   UV_SYNC_EXTRAS UV_INDEX_URL UV_VENV_CLEAR
echo.
echo Examples:
echo   curl -fsSL https://vixues.com.cn/install.bat -o install.bat ^&^& install.bat
echo   scripts\install.bat -SkipStart
exit /b 0
