#!/bin/sh
# Builds gekkoboot for `gcdev hw rehearse`: tools/build-gekkoboot.sh GEKKOBOOT-SOURCE OUTPUT.dol
# Works in a temporary copy. Tested with gekkoboot 28a1bf28. Three things differ from its own build, because it expects an older libogc2 and a real console:
# - SYS_SwitchFiber took six arguments in that libogc2, so the old version comes along.
# - Dolphin has no answer in the register that tells the memory size, so assume 24 MB, which every GameCube has.
# - It is linked with the installed linker script, and not compressed.
set -e
[ $# = 2 ] || { sed -n '2,3p' "$0"; exit 1; }
here=$(mktemp -d "$HOME/.gekkoboot-build.XXXXXX"); trap 'rm -rf "$here"' EXIT; cp -R "$1/source" "$1/stub" "$here"; tag=$(git -C "$1" rev-parse --short HEAD)
cat > "$here/fiber.S" <<'S'
	.globl old_SwitchFiber
old_SwitchFiber:
	mflr	0
	mr	9,1
	stwu	9,-8(8)
	mr	1,8
	stw	0,4(9)
	mtlr	7
	blrl
S
cat > "$here/build.sh" <<'S'
set -e; cd "$1"; PATH=$PATH:/opt/devkitpro/devkitPPC/bin:/opt/devkitpro/tools/bin; ogc=/opt/devkitpro/libogc2/gamecube; flags="-DGEKKO -mogc -mcpu=750 -meabi -mhard-float -I$ogc/include -Os -std=gnu2x -Istub -w"
sed -i "s/^\tSYS_SwitchFiber(/\told_SwitchFiber(/; s/^#include \"stub.h\"/&\nvoid old_SwitchFiber(u32, u32, u32, u32, u32, u32);/; s/= 0x100'0000;/= 0x180'0000;/" source/main.c
grep -q old_SwitchFiber source/main.c && grep -q "0x180'0000" source/main.c || { echo "This gekkoboot differs from the one this script knows"; exit 1; }
sed "s/@VCS_TAG@/$2/" source/version.c.in > version.c
powerpc-eabi-gcc $flags -fPIC -ffreestanding -mno-eabi -nostdlib -Tstub/link.ld stub/stub.c -o stub.elf; powerpc-eabi-objcopy -O binary stub.elf stub.bin
powerpc-eabi-objcopy -I binary -O elf32-powerpc -B powerpc --rename-section .data=.rodata.stub,alloc,load,readonly,data,contents stub.bin stub.o
powerpc-eabi-gcc $flags -Isource source/*.c source/fatfs/ff.c source/fatfs/ffsystem.c source/fatfs/ffunicode.c version.c stub.o fiber.S -Wl,--defsym=stub=_binary_stub_bin_start,--defsym=stub_size=_binary_stub_bin_size,--defsym=__xfb=0xC1700000,--defsym=__Arena1Hi=0x81700000 -L$ogc/lib -logc -lm -o out.elf
elf2dol out.elf out.dol
S
docker run --rm --label gcdev=1 -v "$here:$here" gcdev:1 sh "$here/build.sh" "$here" "$tag"; cp "$here/out.dol" "$2"; echo "Built $2 from gekkoboot $tag"
