.section .text
.global _start
.type _start,@function
_start:
    movq (%rsp), %r12
    leaq 8(%rsp), %r13
    leaq 16(%rsp,%r12,8), %r14

    # Keep the full checker for eligible-range candidates and malformed calls.
    cmpq $8, %r12
    jb .Lchecked
    movq 8(%r13), %rax
    testq %rax, %rax
    jz .Lchecked
    cmpl $0x676e6172, (%rax)       # "rang"
    jne .Lbaseline
    cmpw $0x0065, 4(%rax)          # "e\0"
    jne .Lbaseline
    movq 24(%r13), %rax
    testq %rax, %rax
    jz .Lchecked
    cmpl $0x30303036, (%rax)       # "6000"
    jne .Lbaseline

.Lchecked:
    leaq checked_name(%rip), %rsi
    jmp .Lresolve
.Lbaseline:
    leaq baseline_name(%rip), %rsi
    jmp .Lresolve

.Lresolve:
    movq %rsi, %rbx
.Lresolve_argv0:
    movq (%r13), %rsi
    testq %rsi, %rsi
    jz .Lexit
    xorq %rcx, %rcx
    xorq %rdx, %rdx
.Lscan_argv0:
    movb (%rsi,%rcx), %al
    testb %al, %al
    jz .Lcopy_directory
    cmpb $'/', %al
    jne .Lnext_argv0
    leaq 1(%rcx), %rdx
.Lnext_argv0:
    incq %rcx
    jmp .Lscan_argv0
.Lcopy_directory:
    leaq executable_path(%rip), %rdi
    testq %rdx, %rdx
    jnz .Lcopy_prefix
    leaq dot_slash(%rip), %rsi
    movw (%rsi), %ax
    movw %ax, (%rdi)
    addq $2, %rdi
    jmp .Lappend_name
.Lcopy_prefix:
    movq %rdx, %rcx
    rep movsb
.Lappend_name:
    movq %rbx, %rsi
.Lcopy_name:
    movb (%rsi), %cl
    movb %cl, (%rdi)
    incq %rsi
    incq %rdi
    testb %cl, %cl
    jne .Lcopy_name

    leaq executable_path(%rip), %rdi
    movq %r14, %rdx
    # Branch on the filename selected above.
    leaq checked_name(%rip), %rax
    cmpq %rax, %rbx
    je .Lexec_original
    leaq fast_argv(%rip), %rsi
    leaq executable_path(%rip), %rax
    movq %rax, fast_argv(%rip)
    movq 8(%r13), %rax
    movq %rax, fast_argv+8(%rip)
    movq 16(%r13), %rax
    movq %rax, fast_argv+16(%rip)
    movq 24(%r13), %rax
    movq %rax, fast_argv+24(%rip)
    jmp .Lexec
.Lexec_original:
    movq %r13, %rsi
.Lexec:
    movq $59, %rax                 # execve
    syscall
.Lexit:
    movq $1, %rax                  # write(2, "dispatch exec failed\n", 21)
    movq $2, %rdi
    leaq error_message(%rip), %rsi
    movq $21, %rdx
    syscall
    movq $60, %rax                 # exit(127)
    movq $127, %rdi
    syscall
    ud2

.section .rodata
dot_slash:
    .ascii "./"
checked_name:
    .asciz "run-case-checked"
baseline_name:
    .asciz "baseline"
error_message:
    .ascii "dispatch exec failed\n"

.section .bss
.align 8
executable_path:
    .skip 4096
fast_argv:
    .quad 0, 0, 0, 0, 0

.section .note.GNU-stack,"",@progbits
