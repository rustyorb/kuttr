"""Read-only USBPRINT queries: no WriteFile, HP-GL, reset, or vendor commands."""
import ctypes
from ctypes import wintypes as w
import datetime
import json
from pathlib import Path
import winreg

# Microsoft SDK shared/usbprint.h: FILE_DEVICE_UNKNOWN, functions 12/13,
# METHOD_BUFFERED, FILE_ANY_ACCESS. Official semantics in Microsoft Learn.
QUERIES = [('lpt_status', (0x22 << 16) | (12 << 2), 4),
           ('ieee1284_id', (0x22 << 16) | (13 << 2), 1024)]
key_path = r'SYSTEM\CurrentControlSet\Control\Print\Monitors\USB Monitor\Ports\USB002'
with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
    device = winreg.QueryValueEx(key, 'Device Id')[0]
    device_path = winreg.QueryValueEx(key, 'Device Path')[0]
if not device.upper().startswith('USB\\VID_0F0B&PID_002A\\'):
    raise RuntimeError('USB002 no longer identifies the expected GCC interface.')

k = ctypes.WinDLL('kernel32', use_last_error=True)
k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
k.CreateFileW.restype = w.HANDLE
k.DeviceIoControl.argtypes = [w.HANDLE, w.DWORD, w.LPVOID, w.DWORD, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID]
k.DeviceIoControl.restype = w.BOOL
k.CloseHandle.argtypes = [w.HANDLE]
k.CloseHandle.restype = w.BOOL

result = {'timeUtc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
          'device': device, 'port': 'USB002', 'motionCommandsSent': False, 'queries': []}
# The two queries permit FILE_ANY_ACCESS. Request no data read/write access.
handle = k.CreateFileW(device_path, 0, 3, None, 3, 0, None)
if handle == w.HANDLE(-1).value:
    code = ctypes.get_last_error()
    result['openError'] = {'code': code, 'message': ctypes.FormatError(code)}
else:
    try:
        for name, code, size in QUERIES:
            buffer = ctypes.create_string_buffer(size)
            returned = w.DWORD()
            ok = k.DeviceIoControl(handle, code, None, 0, buffer, size, ctypes.byref(returned), None)
            entry = {'query': name, 'success': bool(ok), 'returnedBytes': returned.value}
            if ok:
                raw = buffer.raw[:returned.value]
                entry['hex'] = raw.hex()
                if name == 'ieee1284_id':
                    entry['textAfterLength'] = raw[2:].rstrip(b'\0').decode('ascii', errors='replace')
            else:
                error = ctypes.get_last_error()
                entry.update(errorCode=error, error=ctypes.FormatError(error))
            result['queries'].append(entry)
    finally:
        k.CloseHandle(handle)
Path(__file__).with_name('usb-status-probe.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result, indent=2), flush=True)
