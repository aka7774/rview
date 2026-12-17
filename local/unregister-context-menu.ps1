param([switch]$DryRun)
$ErrorActionPreference = 'Stop'
foreach ($kind in @('Directory', 'Directory\Background')) {
  foreach ($verb in @('RView', 'RViewMarkdown')) {
    $key = "HKCU:\Software\Classes\$kind\shell\$verb"
    if ($DryRun) { Write-Output "Remove if present: $key"; continue }
    if (Test-Path -LiteralPath $key) { Remove-Item -LiteralPath $key -Recurse -Force }
  }
}
