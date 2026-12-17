param(
    [string]$ExePath = (Join-Path $env:LOCALAPPDATA 'Programs\RView\RView.exe'),
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
if ($DryRun) {
    $ExePath = [IO.Path]::GetFullPath($ExePath)
} else {
    $ExePath = (Resolve-Path -LiteralPath $ExePath).Path
    if (-not (Test-Path -LiteralPath $ExePath -PathType Leaf)) { throw 'Executable must be a file.' }
}
if ($ExePath.Contains('"')) { throw 'Executable path cannot contain a double quote.' }
$read = [string][char]0x3092 + [string][char]0x8aad + [char]0x3080
$prefix = 'RView ' + [char]0x3067
function Register-RViewVerb($kind, $verb, $label, $argsText) {
    $key = "HKCU:\Software\Classes\$kind\shell\$verb"
    $command = '"' + $ExePath + '" ' + $argsText
    if ($DryRun) {
        Write-Output "$key : $command"
        return
    }
    New-Item -Path "$key\command" -Force | Out-Null
    Set-Item -LiteralPath $key -Value $label
    New-ItemProperty -LiteralPath $key -Name Icon -Value ('"' + $ExePath + '",0') -Force | Out-Null
    Set-Item -LiteralPath "$key\command" -Value $command
}
foreach ($kind in @('Directory', 'Directory\Background')) {
    # Appending \. protects roots and trailing separators under Windows argv parsing.
    $argument = if ($kind -eq 'Directory') { '"%1\."' } else { '"%V\."' }
    Register-RViewVerb $kind RView ($prefix + [char]0x958b + [char]0x304f) $argument
    Register-RViewVerb $kind RViewMarkdown ($prefix + ' Markdown ' + $read) ('--markdown ' + $argument)
}
Register-RViewVerb 'SystemFileAssociations\.pdf' RViewPDF ($prefix + ' PDF ' + $read) '--pdf "%1"'
if (-not $DryRun) { Write-Output "Registered for current user: $ExePath" }
