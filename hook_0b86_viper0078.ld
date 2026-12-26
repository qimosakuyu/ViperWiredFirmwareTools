MEMORY
{
    TAIL (rx) : ORIGIN = 0x2000D180, LENGTH = 2048
}

SECTIONS
{
    .text : ALIGN(4)
    {
        KEEP(*(.text.entry))
        *(.text*)
        *(.rodata*)
    } > TAIL

    ASSERT(SIZEOF(.data) == 0 && SIZEOF(.bss) == 0, "no .data/.bss")

    /DISCARD/ :
    {
        *(.ARM.exidx*)
        *(.ARM.attributes*)
        *(.comment*)
    }
}
