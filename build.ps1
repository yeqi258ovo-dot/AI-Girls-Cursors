[CmdletBinding()]
param(
    [string]$OutputDirectory = (Join-Path $PSScriptRoot 'output'),
    [switch]$CheckPreviews
)

$ErrorActionPreference = 'Stop'
$framework = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
if (!(Test-Path -LiteralPath (Join-Path $framework 'csc.exe'))) {
    $framework = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319'
}
$compilerPath = Join-Path $framework 'csc.exe'
if (!(Test-Path -LiteralPath $compilerPath)) { throw 'The .NET Framework C# compiler was not found.' }
$dest = [IO.Directory]::CreateDirectory($OutputDirectory).FullName
$program = Join-Path $dest 'AICharacterCursors.exe'
$sourceFile = Join-Path $PSScriptRoot 'CursorChooser.cs'
& $compilerPath /nologo /target:winexe /platform:anycpu /optimize+ /codepage:65001 /warn:4 /warnaserror+ /reference:System.Windows.Forms.dll /reference:System.Drawing.dll "/out:$program" $sourceFile
if ($LASTEXITCODE -ne 0) { throw "Compilation failed with exit code $LASTEXITCODE." }
$checks = Start-Process -FilePath $program -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru
if ($checks.ExitCode -ne 0) { throw "Cursor switch and restore self-test failed with exit code $($checks.ExitCode)." }
if ($CheckPreviews) {
    $previewCheck = Start-Process -FilePath $program -ArgumentList '--smoke-test' -WindowStyle Hidden -Wait -PassThru
    if ($previewCheck.ExitCode -ne 0) { throw "Preview test failed with exit code $($previewCheck.ExitCode)." }
}
Write-Output $program
