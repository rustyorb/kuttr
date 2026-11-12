"""Read-only inspection of the vendor's public USB transport wrapper."""
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32
pe=pefile.PE('research/vlcd2/VLCD2/usbapi.dll')
image=pe.get_memory_mapped_image()
exports=sorted(pe.DIRECTORY_ENTRY_EXPORT.symbols,key=lambda s:s.address)
dis=Cs(CS_ARCH_X86,CS_MODE_32)
for i,symbol in enumerate(exports):
    if symbol.name not in (b'OpenUSBDevice',b'OpenUSBDeviceEx',b'SendDataToUSBDevice',b'SendDataToUSBDeviceB'):
        continue
    end=exports[i+1].address
    print('\n',symbol.name.decode())
    for inst in dis.disasm(image[symbol.address:end],pe.OPTIONAL_HEADER.ImageBase+symbol.address):
        print(f'{inst.address:x}: {inst.mnemonic} {inst.op_str}')
