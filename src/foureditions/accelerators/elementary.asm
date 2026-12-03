; elementary.asm -- elementary operations on text, in NASM (Jorge, 2026-11-01:
; «las operaciones más sencillas como suprimir un caracter… hácelas en nasm»).
;
; Remove a character from a text, in the three widths in which CPython stores a str
; (1, 2 or 4 bytes per character). System V AMD64 convention:
;   rdi = destination, rsi = source, rdx = n characters, rcx = character to remove
;   returns in rax how many characters remained
;
; It is wrapped by `elementary_fast.pyx`; it is used by `elementary.py`. Joining or
; appending is not here: measured, Python's concatenation (one memory copy) is faster
; than going to and from a routine (83 ns against 129 ns per pair of short phrases).
default rel
section .text
global remove_u8, remove_u16, remove_u32


remove_u8:
    xor     rax, rax
    test    rdx, rdx
    jz      .done
.loop:
    movzx   r8d, byte [rsi]
    inc     rsi
    cmp     r8, rcx
    je      .skip
    mov     byte [rdi + rax], r8b
    inc     rax
.skip:
    dec     rdx
    jnz     .loop
.done:
    ret

remove_u16:
    xor     rax, rax
    test    rdx, rdx
    jz      .done
.loop:
    movzx   r8d, word [rsi]
    add     rsi, 2
    cmp     r8, rcx
    je      .skip
    mov     word [rdi + rax*2], r8w
    inc     rax
.skip:
    dec     rdx
    jnz     .loop
.done:
    ret

remove_u32:
    xor     rax, rax
    test    rdx, rdx
    jz      .done
.loop:
    mov     r8d, dword [rsi]
    add     rsi, 4
    cmp     r8, rcx
    je      .skip
    mov     dword [rdi + rax*4], r8d
    inc     rax
.skip:
    dec     rdx
    jnz     .loop
.done:
    ret
