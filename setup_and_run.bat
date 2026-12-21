@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0Customer360Setup.exe" (
    "%~dp0Customer360Setup.exe"
) else (
    echo [INFO] Customer360Setup.exe not found — building it with Windows csc.exe...
    if exist "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe" (
        "C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:exe /out:"%~dp0Customer360Setup.exe" "%~dp0launcher\Customer360Setup.cs"
        "%~dp0Customer360Setup.exe"
    ) else (
        echo [ERROR] .NET Framework csc.exe not found. Please install prerequisites manually per README.md.
        pause
    )
)
