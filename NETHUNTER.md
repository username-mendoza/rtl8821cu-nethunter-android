# RTL8821CU / RTL8811CU on Kali NetHunter (Android 5.4 Clang/CFI kernel)

Working setup for Motorola Moto G71 5G (corfur), kernel `5.4.233-moto-g88e7c5691dd0`, Magisk v30.7.  
Adapter: **VID=0bda PID=c811** (RTL8811CU), plugged via OTG. Creates `wlan1` in monitor mode.

---

## Why this is hard

The vendor kernel was compiled with **Clang 11** and has:

| Feature | Effect on out-of-tree GCC modules |
|---|---|
| `CONFIG_CFI_CLANG=y` | Adds `cfi_check_fn cfi_check` to `struct module` before `init` — shifts init pointer offset from 0x170 → 0x178. Module's `mod->init` reads as NULL → init never called. |
| `CONFIG_CFI_CLANG=y` | `do_one_initcall` does a CFI-checked indirect call to `mod->init`. GCC module has no `__cfi_check` symbol → `cfi_slowpath_handler` finds NULL → `panic()`. |
| `CONFIG_MODVERSIONS=y` | Module must have `__versions` section with matching CRCs. Wrong CRCs → EINVAL on every symbol. |
| `CONFIG_SHADOW_CALL_STACK=y` | x18 reserved as SCS register — module must be compiled with `-ffixed-x18 -fsanitize=shadow-call-stack`. |
| `CONFIG_DYNAMIC_FTRACE=y` + `CONFIG_ARM64_MODULE_PLTS=y` | Module needs `.text.ftrace_trampoline` section — absent → ENOEXEC from `module_init_ftrace_plt`. |

---

## Fixes applied

### 1. kernel-src/include/generated/autoconf.h

Added to the end:
```c
#define CONFIG_MODVERSIONS 1
#define CONFIG_DYNAMIC_FTRACE 1
#define CONFIG_CFI_CLANG 1
#define CONFIG_CFI_CLANG_SHADOW 1
```

**Do NOT add these to `auto.conf`** — that would add Clang-only flags (`-fsanitize=cfi`) to KBUILD_CFLAGS and break GCC compilation.

`CONFIG_CFI_CLANG` is needed purely so `struct module` in our compiled `__this_module` includes the `cfi_check` field, matching the running kernel's layout.

### 2. `__cfi_check` stub — `os_dep/linux/os_intfs.c`

```c
#ifdef CONFIG_CFI_CLANG
/* Permissive CFI check stub for GCC-compiled module on CFI_CLANG kernel */
void __cfi_check(uint64_t id, void *ptr, void *diag) {}
#endif
```

`cfi_init()` in `kernel/module.c` calls `find_kallsyms_symbol_value(mod, "__cfi_check")` and stores it in `mod->cfi_check`. With our stub, the CFI slowpath calls our no-op instead of panicking.

### 3. VFS namespace — `os_dep/linux/usb_intf.c`

Changed version gate from `>= KERNEL_VERSION(5, 10, 0)` to `>= KERNEL_VERSION(5, 4, 0)`:
```c
#if (LINUX_VERSION_CODE >= KERNEL_VERSION(5, 4, 0) && ...)
    MODULE_IMPORT_NS(VFS_internal_I_am_really_a_filesystem_and_am_NOT_a_driver);
#endif
```

### 4. `patch_ko.py` — post-build binary patcher

Run after every `make`:
```
python3 patch_ko.py 8821cu.ko
```

Does two things:
- **`__versions` zeroing**: zeros all entries except `module_layout` (CRC `0xfe3c41cc` extracted from vendor modules). Kernel uses "no symbol version" fallthrough for all other symbols → no EINVAL.
- **`.text.ftrace_trampoline` size fix**: sets `sh_size=12`, `sh_addralign=4`. (Note: `module_frob_arch_sections` already handles this dynamically — this is belt-and-suspenders.)

### 5. module_layout CRC

`Module.symvers` has `module_layout` set to `0xfe3c41cc` — extracted from vendor `.ko` files on the device using correct ARM64 struct alignment (8-byte `unsigned long crc` + 56-byte name = 64 bytes per entry, name at offset 8).

---

## Build

### Prerequisites

```bash
apt-get install gcc-aarch64-linux-gnu make
```

You need the device's kernel source tree with `include/generated/autoconf.h` modified as above.

### Compile

```bash
make -j$(nproc) \
  ARCH=arm64 \
  CROSS_COMPILE=aarch64-linux-gnu- \
  KSRC=/path/to/kernel-src \
  KVER=5.4.233-moto-g88e7c5691dd0 \
  CONFIG_PLATFORM_I386_PC=n

python3 patch_ko.py 8821cu.ko
```

---

## Magisk module

Structure:
```
META-INF/com/google/android/update-binary
META-INF/com/google/android/updater-script
module.prop
service.sh
customize.sh
system/vendor/lib/modules/5.4-gki/8821cu.ko
```

`service.sh` waits for `sys.boot_completed=1` then `insmod`s the `.ko`.

---

## Usage on device

```bash
# In NetHunter Kali chroot terminal:
ip link set wlan1 down
iw dev wlan1 set type monitor
ip link set wlan1 up
wifite -i wlan1
```

---

## Tested on

| Device | Kernel | Android | Magisk |
|---|---|---|---|
| Motorola Moto G71 5G (corfur) | 5.4.233-moto-g88e7c5691dd0 | Android 12 | v30.7 |
