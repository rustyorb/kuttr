[CmdletBinding()]
param([switch]$CheckOnly)

# Configure only the currently connected GCC common-USB interface.
# No print job, reset, test page, cutter command, or default-printer change.
$ErrorActionPreference = 'Stop'
$projectFolder = Split-Path -Parent $PSScriptRoot
$reportFile = Join-Path $projectFolder 'research\connection-setup.json'
$queueName = 'PEELRIOT - GCC Bengal BN-60'
$driverName = 'Generic / Text Only'
$result = [ordered]@{ status = 'checking'; queue = $queueName; driver = $driverName; time = (Get-Date).ToString('o'); commandsSent = $false }

try {
    $devices = @(Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB\VID_0F0B&PID_002A\*' -and $_.Status -eq 'OK' })
    if ($devices.Count -ne 1) { throw 'Exactly one connected GCC common-USB device is required. Connect and power on the BN-60.' }
    $device = $devices[0]
    $service = (Get-PnpDeviceProperty -InstanceId $device.InstanceId -KeyName 'DEVPKEY_Device_Service').Data
    if ($service -ne 'usbprint') { throw 'The GCC device is not using Windows USB Printing Support. No changes made.' }

    # Cross-check the print monitor's actual USB identity, not just a port number.
    $ports = @(Get-PrinterPort | Where-Object { $_.Name -match '^USB\d+$' })
    $matchingPorts = @($ports | Where-Object {
        $mapping = Get-ItemProperty -LiteralPath ('HKLM:\SYSTEM\CurrentControlSet\Control\Print\Monitors\USB Monitor\Ports\' + $_.Name) -ErrorAction SilentlyContinue
        $mapping -and $mapping.'Device Id' -eq $device.InstanceId
    })
    if ($matchingPorts.Count -ne 1) { throw 'Could not uniquely match the connected GCC device to its Windows USB printer port. No changes made.' }
    $portName = $matchingPorts[0].Name
    $result['device'] = $device.InstanceId
    $result['port'] = $portName

    $inboxFolders = @(Get-ChildItem -LiteralPath "$env:WINDIR\System32\DriverStore\FileRepository" -Directory -Filter 'prnge001.inf_amd64*')
    if (-not $inboxFolders) { throw 'The Microsoft Generic / Text Only driver was not found in the Windows driver store.' }
    $inboxFolder = $inboxFolders[0].FullName
    $driverInf = Join-Path $inboxFolder 'prnge001.inf'
    $catalog = Join-Path $inboxFolder 'prnge001.cat'
    $signature = Get-AuthenticodeSignature -LiteralPath $catalog
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') {
        throw 'The inbox driver catalog does not have a valid Microsoft signature.'
    }
    $result['driverInf'] = $driverInf
    $result['catalogSignature'] = [string]$signature.Status

    $existing = Get-Printer -Name $queueName -ErrorAction SilentlyContinue
    if ($existing -and ($existing.PortName -ne $portName -or $existing.DriverName -ne $driverName)) {
        throw 'A queue with this name already points to a different port or driver. It was left unchanged.'
    }
    if ($CheckOnly) {
        $result['status'] = 'ready-for-setup'
        $result | ConvertTo-Json -Depth 4
        exit 0
    }

    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Windows administrator approval is required to register this printer driver and queue.'
    }
    if (-not (Get-PrinterDriver -Name $driverName -ErrorAction SilentlyContinue)) {
        Add-PrinterDriver -Name $driverName -InfPath $driverInf
    }
    if (-not $existing) {
        Add-Printer -Name $queueName -DriverName $driverName -PortName $portName -PrintProcessor 'winprint' -Datatype 'RAW' -Comment 'PEELRIOT HP-GL output to the connected GCC Bengal BN-60. Do not print ordinary documents or Windows test pages here.'
    }
    $configured = Get-Printer -Name $queueName
    if ($configured.PortName -ne $portName -or $configured.DriverName -ne $driverName -or $configured.Datatype -ne 'RAW' -or $configured.PrintProcessor -ne 'winprint') {
        throw 'Queue verification failed. No test job was sent.'
    }
    $result['status'] = 'configured'
    $result['printProcessor'] = $configured.PrintProcessor
    $result['datatype'] = $configured.Datatype
    $result['message'] = 'Windows queue configured. Physical communication and motion remain untested. No test job sent.'
    $result | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $reportFile -Encoding UTF8
    $result | ConvertTo-Json -Depth 4
} catch {
    $result['status'] = 'error'
    $result['message'] = $_.Exception.Message
    $result | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $reportFile -Encoding UTF8
    Write-Error $_
    exit 1
}
