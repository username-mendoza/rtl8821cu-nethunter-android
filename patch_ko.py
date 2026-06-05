#!/usr/bin/env python3
"""
Patch 8821cu.ko for Motorola corfur (kernel 5.4.233):
1. Fix .text.ftrace_trampoline section: sh_size 1->12, sh_addralign 1->4
   (struct plt_entry is 12 bytes; 1-byte section causes buffer overflow)
2. Zero all __versions entries except module_layout (bypass CRC checks)
"""
import struct
import sys

ko_path = sys.argv[1] if len(sys.argv) > 1 else '/home/mendoza/nethunter-setup/rtl8821cu/8821cu.ko'

with open(ko_path, 'rb') as f:
    data = bytearray(f.read())

# Parse ELF64 header
e_shoff     = struct.unpack_from('<Q', data, 40)[0]
e_shentsize = struct.unpack_from('<H', data, 58)[0]
e_shnum     = struct.unpack_from('<H', data, 60)[0]
e_shstrndx  = struct.unpack_from('<H', data, 62)[0]

shstr_off = struct.unpack_from('<Q', data, e_shoff + e_shstrndx * e_shentsize + 24)[0]

ftrace_fixed = False
versions_fixed = 0
versions_skipped = 0

for i in range(e_shnum):
    sec = e_shoff + i * e_shentsize
    name_off  = struct.unpack_from('<I', data, sec)[0]
    sh_offset = struct.unpack_from('<Q', data, sec + 24)[0]
    sh_size   = struct.unpack_from('<Q', data, sec + 32)[0]
    sh_align  = struct.unpack_from('<Q', data, sec + 48)[0]

    name = data[shstr_off + name_off : shstr_off + name_off + 64].split(b'\x00')[0].decode('utf-8', 'ignore')

    # Fix 1: .text.ftrace_trampoline must be >= 12 bytes for struct plt_entry
    if name == '.text.ftrace_trampoline':
        print(f'[ftrace] Section "{name}": sh_size={sh_size}, sh_addralign={sh_align}')
        if sh_size < 12:
            struct.pack_into('<Q', data, sec + 32, 12)   # sh_size = 12
            struct.pack_into('<Q', data, sec + 48, 4)    # sh_addralign = 4
            print(f'[ftrace] Fixed: sh_size=12, sh_addralign=4')
            ftrace_fixed = True
        else:
            print(f'[ftrace] Already large enough, no change')

    # Fix 2: zero all __versions entries except module_layout
    if name == '__versions':
        n = sh_size // 64
        print(f'[versions] {n} entries')
        for j in range(n):
            eo = sh_offset + j * 64
            sym = bytes(data[eo+8:eo+64]).split(b'\x00')[0].decode('ascii', 'ignore')
            if sym and sym != 'module_layout':
                data[eo:eo+64] = b'\x00' * 64
                versions_fixed += 1
            else:
                versions_skipped += 1
        print(f'[versions] Zeroed {versions_fixed}, kept {versions_skipped}')

print(f'ftrace_fixed={ftrace_fixed}, versions_fixed={versions_fixed}')

with open(ko_path, 'wb') as f:
    f.write(data)
print(f'Written to {ko_path}')
