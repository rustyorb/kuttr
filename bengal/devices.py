"""Windows RAW print transport, restricted to explicitly selected GCC queues, and an honest
picture of whether a cutter is actually behind the queue's USB port.

Windows keeps three separate views and none of them alone says "the cutter is connected":

* ``Get-Printer``: the queue. It exists whether or not any hardware is plugged in.
* ``Get-PnpDevice -PresentOnly``: the USB interfaces present right now. The cutter is
  ``USB\\VID_0F0B&PID_002A\\<instance>``; the queue also has a software node of its own
  (``SWD\\PRINTENUM\\{...}``) that is always "OK" and must never be mistaken for the cutter.
* The link between the two: each present GCC interface has a ``USBPRINT\\...`` child whose
  ``Device Parameters\\PortName`` is the ``USB00n`` port Windows is using for it *now*. The USB
  print monitor's registry (``Monitors\\USB Monitor\\Ports\\USB00n -> Device Id``) is written when
  a port is first created and goes stale when Windows reuses a port name for a new instance
  (observed 2026-11-09), so it is only a fallback. Every time the cutter re-enumerates on a
  different physical port (new cable position, new hub) the queue can be left pointing at a port
  with nothing behind it; jobs then sit in the queue for ever, and fire whenever it comes back.

``assess`` combines the views. ``repair_queue`` moves the queue to the live port. Only
``send_raw`` writes to hardware, and it refuses to queue a job for a port with nothing behind it.
"""
import ctypes
from ctypes import wintypes as w
import json
import os
import re
import subprocess

try:
    import winreg
except ImportError:                                               # not Windows
    winreg = None

GCC_DEVICE_PREFIX = 'USB\\VID_0F0B&PID_002A'
USB_MONITOR_PORTS = r'SYSTEM\CurrentControlSet\Control\Print\Monitors\USB Monitor\Ports'
PRINTERS_QUERY = "Get-Printer | Select-Object Name,DriverName,PortName,@{Name='PrinterStatus';Expression={[string]$_.PrinterStatus}} | ConvertTo-Json -Compress"
# Present GCC interfaces, the present USBPRINT children (with the port each one owns and its PnP
# parent), and any present USB device Windows could not bring up: a bad cable shows there as
# "Unknown USB Device (Device Descriptor Request Failed)", Code 43.
PRESENT_QUERY = ("Get-PnpDevice -PresentOnly | Where-Object { $_.InstanceId -like 'USB\\VID_0F0B&PID_002A*' -or $_.InstanceId -like 'USBPRINT\\*' -or ($_.Class -eq 'USB' -and $_.Status -ne 'OK') } "
                 "| ForEach-Object { $port = $null; $parent = $null; if ($_.InstanceId -like 'USBPRINT\\*') { "
                 "$port = (Get-ItemProperty ('HKLM:\\SYSTEM\\CurrentControlSet\\Enum\\' + $_.InstanceId + '\\Device Parameters') -ErrorAction SilentlyContinue).PortName; "
                 "$parent = (Get-PnpDeviceProperty -InstanceId $_.InstanceId -KeyName DEVPKEY_Device_Parent -ErrorAction SilentlyContinue).Data }; "
                 "[pscustomobject]@{ Status = [string]$_.Status; Problem = [string]$_.Problem; Class = [string]$_.Class; FriendlyName = [string]$_.FriendlyName; "
                 "InstanceId = $_.InstanceId; PortName = $port; Parent = $parent } } | ConvertTo-Json -Compress")


def powershell_json(command):
    result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
                             '[Console]::OutputEncoding = [System.Text.Encoding]::UTF8\n'+command],
                            capture_output=True, encoding='utf-8', errors='replace', timeout=25,
                            creationflags=0x08000000 if os.name == 'nt' else 0)
    if result.returncode:
        raise RuntimeError('Windows could not list the devices. '+result.stderr.strip()[:250])
    value = json.loads(result.stdout.lstrip('﻿').strip() or '[]')
    return value if isinstance(value, list) else [value]


def is_gcc_queue(printer):
    return bool(re.search(r'\bGCC\b|Bengal', str(printer.get('Name', ''))+' '+str(printer.get('DriverName', '')), re.I))


def usb_ports():
    """``{'USB003': 'USB\\VID_0F0B&PID_002A\\6&...'}`` from the USB print monitor's registry."""
    ports = {}
    if winreg is None:
        return ports
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, USB_MONITOR_PORTS) as key:
            index = 0
            while True:
                try:
                    name = winreg.EnumKey(key, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(key, name) as port:
                        ports[name] = str(winreg.QueryValueEx(port, 'Device Id')[0])
                except OSError:
                    continue
    except OSError:
        pass
    return ports


def assess(printers, present, ports):
    """One truthful picture from the three Windows views (see the module docstring).

    Each printer gains ``supported`` (a GCC/Bengal queue) and ``portLive`` (a present GCC device
    sits behind its port). ``cutter`` says whether a cutter is present, which ports map to it and
    whether it has moved away from the supported queues. ``usb`` lists only real GCC interfaces,
    ``children`` their USBPRINT nodes, and other failing USB devices go to ``faults``.
    """
    gcc = [d for d in present if str(d.get('InstanceId', '')).upper().startswith(GCC_DEVICE_PREFIX)]
    children = [d for d in present if str(d.get('InstanceId', '')).upper().startswith('USBPRINT\\')]
    faults = [d for d in present if d not in gcc and d not in children and str(d.get('Class', '')) == 'USB']
    live_ids = {str(d['InstanceId']).lower() for d in gcc if str(d.get('Status', 'OK')) == 'OK'}
    # The present child of a live interface names the port in use now; the registry is the fallback.
    live_ports = sorted({str(d['PortName']) for d in children if d.get('PortName') and str(d.get('Parent', '')).lower() in live_ids})
    if not live_ports:
        live_ports = sorted(port for port, device in ports.items() if str(device).lower() in live_ids)
    for printer in printers:
        printer['supported'] = is_gcc_queue(printer)
        printer['portLive'] = printer.get('PortName') in live_ports
    queues = [p for p in printers if p['supported']]
    connected = [p for p in queues if p['portLive']]
    moved = bool(live_ids) and bool(queues) and not connected
    if connected:
        message = f"The cutter is connected on {connected[0]['PortName']} and the queue points to it."
    elif moved:
        message = (f"Windows now sees the cutter on {', '.join(live_ports) or 'a new USB port'}; the queue still points to "
                   f"{queues[0].get('PortName', '?')}. Repair the connection before cutting.")
    elif live_ids and not queues:
        message = 'The cutter is on USB but has no cutter queue yet. Run tools\\Connect-Cutter.ps1 to create one.'
    elif queues:
        message = 'No cutter on USB right now. Check the cable at both ends and that the Bengal is powered on.'
    else:
        message = 'Connect the USB cable and power on the cutter.'
    cutter = {'present': bool(live_ids), 'ports': live_ports, 'instances': sorted(live_ids), 'moved': moved}
    return {'printers': printers, 'usb': gcc, 'children': children, 'faults': faults, 'cutter': cutter, 'message': message}


def discover():
    if os.name != 'nt':
        return {**assess([], [], {}), 'message': 'USB cutting is available on Windows.'}
    return assess(powershell_json(PRINTERS_QUERY), powershell_json(PRESENT_QUERY), usb_ports())


def _selected_queue(printer_name):
    """The named queue, re-enumerated now, or a ValueError. Never the system default printer."""
    printers = powershell_json(PRINTERS_QUERY)
    selected = next((p for p in printers if p.get('Name') == printer_name), None)
    if not selected or not is_gcc_queue(selected):
        raise ValueError('Select an installed GCC/Bengal printer queue first.')
    return selected


def _status_of(selected):
    return assess([selected], powershell_json(PRESENT_QUERY), usb_ports())


def repair_queue(printer_name):
    """Point the queue at the USB port Windows currently maps to the cutter.

    Also clears the queue's "work offline" flag, which Windows sets when the old port's device
    vanished and never clears on its own once the port has changed, and cancels jobs that were
    waiting on the dead port, so they cannot fire unexpectedly the moment the port goes live.
    Sends nothing.
    """
    if os.name != 'nt':
        raise ValueError('USB cutting requires Windows.')
    selected = _selected_queue(printer_name)
    status = _status_of(selected)
    cutter = status['cutter']
    if not cutter['present']:
        raise ValueError('Connect the cutter first. Windows sees no GCC USB device, so there is nothing to point the queue at.')
    if not cutter['ports']:
        raise ValueError('Windows has not given the cutter a USB printer port yet. Wait a few seconds and try again.')
    if len(cutter['ports']) > 1:
        raise ValueError(f"Windows maps the cutter to several USB ports ({', '.join(cutter['ports'])}). Unplug any second cutter and try again.")
    port = cutter['ports'][0]
    if selected['portLive']:
        return {'port': port, 'moved': False, 'cancelledJobs': 0, 'message': f'The queue already points to the cutter on {port}. Nothing to repair.'}
    if re.search(r'[\x00-\x1f"`$]', printer_name):
        raise ValueError('The queue name contains characters that cannot be used.')
    name = printer_name.replace("'", "''")
    result = powershell_json(f"""$name = '{name}'; $port = '{port}'
$out = [ordered]@{{}}
$jobs = @(Get-PrintJob -PrinterName $name)
foreach ($job in $jobs) {{ Remove-PrintJob -InputObject $job }}
$out.cancelledJobs = $jobs.Count
Set-Printer -Name $name -PortName $port
$printer = Get-CimInstance Win32_Printer -Filter ("Name='" + $name.Replace("'", "\\'") + "'")
if ($printer.WorkOffline) {{ $printer | Set-CimInstance -Property @{{ WorkOffline = $false }} }}
$after = Get-Printer -Name $name
$out.port = $after.PortName
$out.status = [string]$after.PrinterStatus
$out | ConvertTo-Json -Compress""")[0]
    if result.get('port') != port:
        raise RuntimeError(f"Windows left the queue on {result.get('port')}. Run tools\\Connect-Cutter.ps1 from an administrator shell.")
    cancelled = int(result.get('cancelledJobs') or 0)
    message = f'The queue now points to {port}, where Windows sees the cutter.'
    if cancelled:
        message += f" {cancelled} waiting job{'s were' if cancelled != 1 else ' was'} cancelled; preview and send again."
    return {'port': port, 'moved': True, 'cancelledJobs': cancelled, 'status': result.get('status'), 'message': message}


def send_raw(printer_name, data, title='kuttr'):
    if os.name != 'nt':
        raise ValueError('USB cutting requires Windows.')
    # Re-enumerate at send time: never fall back to the system default printer.
    selected = _selected_queue(printer_name)
    # Refuse to queue bytes for a port with nothing behind them; they would sit there for ever
    # and fire whenever that port comes back, long after the user has walked away.
    status = _status_of(selected)
    if not status['cutter']['present']:
        raise ValueError('Nothing was sent: no cutter is connected by USB right now. Check the cable at both ends and that the Bengal is on, then preview and send again.')
    if not selected['portLive']:
        raise ValueError(f"Nothing was sent: Windows now sees the cutter on {', '.join(status['cutter']['ports']) or 'a new USB port'}, but the queue still points to "
                         f"{selected.get('PortName', '?')}. Use Repair connection in the connection dialog, then preview and send again.")
    spool = ctypes.WinDLL('winspool.drv', use_last_error=True)
    class DocInfo(ctypes.Structure):
        _fields_ = [('pDocName', w.LPWSTR), ('pOutputFile', w.LPWSTR), ('pDatatype', w.LPWSTR)]
    signatures = {
        'OpenPrinterW': ([w.LPWSTR, ctypes.POINTER(w.HANDLE), w.LPVOID], w.BOOL),
        'StartDocPrinterW': ([w.HANDLE, w.DWORD, ctypes.POINTER(DocInfo)], w.DWORD),
        'StartPagePrinter': ([w.HANDLE], w.BOOL),
        'WritePrinter': ([w.HANDLE, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD)], w.BOOL),
        'EndPagePrinter': ([w.HANDLE], w.BOOL), 'EndDocPrinter': ([w.HANDLE], w.BOOL),
        'AbortPrinter': ([w.HANDLE], w.BOOL), 'ClosePrinter': ([w.HANDLE], w.BOOL),
    }
    for name, (args, result) in signatures.items():
        fn = getattr(spool, name)
        fn.argtypes, fn.restype = args, result
    def check(value):
        if not value:
            raise ctypes.WinError(ctypes.get_last_error())
        return value
    handle = w.HANDLE()
    check(spool.OpenPrinterW(printer_name, ctypes.byref(handle), None))
    started = False
    try:
        job_id = check(spool.StartDocPrinterW(handle, 1, ctypes.byref(DocInfo(title, None, 'RAW'))))
        started = True
        check(spool.StartPagePrinter(handle))
        total = 0
        while total < len(data):
            chunk = data[total:total+4096]
            buffer = ctypes.create_string_buffer(chunk)
            written = w.DWORD()
            check(spool.WritePrinter(handle, buffer, len(chunk), ctypes.byref(written)))
            if not written.value:
                raise RuntimeError('Windows accepted zero bytes. The transfer was aborted.')
            total += written.value
        check(spool.EndPagePrinter(handle))
        check(spool.EndDocPrinter(handle))
        started = False
        return {'status': 'queued', 'jobId': job_id, 'bytes': total,
                'message': f"Sent to the Windows queue on {selected.get('PortName')}. Confirm completion at the cutter; Windows does not report blade progress."}
    finally:
        if started:
            spool.AbortPrinter(handle)
        spool.ClosePrinter(handle)
