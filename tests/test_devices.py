"""The connection picture is built from Windows' separate views and must not lie about the cutter.

Fixtures are the real shapes seen on 2026-11-09, when a flaky USB cable re-enumerated the cutter
three times in ten minutes and the queue was left pointing at dead ports.
"""
import pytest

from bengal import devices
from bengal.devices import assess, is_gcc_queue

QUEUE = {'Name': 'PEELRIOT - GCC Bengal BN-60', 'DriverName': 'Generic / Text Only', 'PortName': 'USB003', 'PrinterStatus': 'Normal'}
OLD = 'USB\\VID_0F0B&PID_002A\\6&1FA74EB7&0&6'          # behind a hub; owned USB003
NEW = 'USB\\VID_0F0B&PID_002A\\5&BE65D1A&0&11'          # direct port; Windows reused the name USB002 for it
REGISTRY = {'USB001': 'USB\\VID_04F9&PID_0062\\U63877K5N289244',
            'USB002': 'USB\\VID_0F0B&PID_002A\\5&be65d1a&0&8',     # stale: the first instance ever on USB002
            'USB003': OLD.lower()}


def interface(instance, status='OK'):
    return {'InstanceId': instance, 'Status': status, 'Class': 'USB', 'FriendlyName': 'USB Printing Support'}


def child(port, parent):
    return {'InstanceId': f'USBPRINT\\UNKNOWNPRINTER\\6&8A78424&0&{port}', 'Status': 'OK', 'Class': 'USB', 'PortName': port, 'Parent': parent}


def test_queue_is_live_when_its_port_is_the_present_child_of_a_present_cutter():
    result = assess([dict(QUEUE)], [interface(OLD), child('USB003', OLD.lower())], REGISTRY)   # PnP and registry differ in case
    assert result['printers'][0]['portLive'] is True
    assert result['cutter']['present'] and result['cutter']['ports'] == ['USB003'] and not result['cutter']['moved']
    assert 'connected on USB003' in result['message']


def test_the_present_child_outranks_the_stale_registry_mapping():
    result = assess([dict(QUEUE)], [interface(NEW), child('USB002', NEW)], REGISTRY)
    assert result['cutter']['ports'] == ['USB002']
    assert result['printers'][0]['portLive'] is False and result['cutter']['moved'] is True
    assert 'USB002' in result['message'] and 'USB003' in result['message'] and 'Repair' in result['message']


def test_registry_is_the_fallback_when_no_child_is_listed():
    result = assess([dict(QUEUE)], [interface(OLD)], REGISTRY)
    assert result['cutter']['ports'] == ['USB003'] and result['printers'][0]['portLive'] is True


def test_absent_cutter_is_said_plainly_and_the_queues_own_node_does_not_count():
    node = {'InstanceId': 'SWD\\PRINTENUM\\{03C5E38D-608D-454D-A59E-7F6BE0D9653B}', 'Status': 'OK', 'Class': 'PrintQueue', 'FriendlyName': QUEUE['Name']}
    result = assess([dict(QUEUE)], [node], REGISTRY)
    assert result['cutter']['present'] is False and result['usb'] == [] and result['faults'] == []
    assert result['printers'][0]['portLive'] is False
    assert result['message'].startswith('No cutter on USB')


def test_failed_usb_devices_are_faults_not_cutters():
    bad = {'InstanceId': 'USB\\VID_0000&PID_0002\\5&BE65D1A&0&7', 'Status': 'Error', 'Class': 'USB', 'FriendlyName': 'Unknown USB Device (Device Descriptor Request Failed)'}
    result = assess([dict(QUEUE)], [bad], REGISTRY)
    assert result['cutter']['present'] is False and result['faults'] == [bad]


def test_send_refuses_when_no_cutter_is_present(monkeypatch):
    monkeypatch.setattr(devices, 'powershell_json', lambda command: [dict(QUEUE)] if 'Get-Printer' in command else [])
    monkeypatch.setattr(devices, 'usb_ports', lambda: REGISTRY)
    with pytest.raises(ValueError, match='no cutter is connected'):
        devices.send_raw(QUEUE['Name'], b'PU;')


def test_send_refuses_when_the_cutter_moved_to_another_port(monkeypatch):
    monkeypatch.setattr(devices, 'powershell_json', lambda command: [dict(QUEUE)] if 'Get-Printer' in command else [interface(NEW), child('USB002', NEW)])
    monkeypatch.setattr(devices, 'usb_ports', lambda: REGISTRY)
    with pytest.raises(ValueError, match='USB002.*USB003.*Repair'):
        devices.send_raw(QUEUE['Name'], b'PU;')


def test_repair_needs_a_present_cutter_and_leaves_a_live_queue_alone(monkeypatch):
    monkeypatch.setattr(devices, 'usb_ports', lambda: REGISTRY)
    monkeypatch.setattr(devices, 'powershell_json', lambda command: [dict(QUEUE)] if 'Get-Printer' in command else [])
    with pytest.raises(ValueError, match='Connect the cutter first'):
        devices.repair_queue(QUEUE['Name'])
    monkeypatch.setattr(devices, 'powershell_json', lambda command: [dict(QUEUE)] if 'Get-Printer' in command else [interface(OLD), child('USB003', OLD)])
    assert devices.repair_queue(QUEUE['Name'])['moved'] is False


def test_office_queue_is_never_supported():
    assert not is_gcc_queue({'Name': 'Brother HL-L2320D series', 'DriverName': 'Brother HL-L2320D series'})
