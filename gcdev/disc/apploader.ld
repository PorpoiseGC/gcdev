OUTPUT_FORMAT("elf32-powerpc")
ENTRY(start)
SECTIONS { . = 0x81200000; .all : { *(.text.first) *(.text*) *(.rodata*) *(.sdata*) *(.data*) *(.sbss*) *(.bss*) *(COMMON) . = ALIGN(32); } /DISCARD/ : { *(.comment) *(.eh_frame) *(.gnu.attributes) } }
