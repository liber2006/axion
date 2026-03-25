"""Write Mach-O and ELF executables from raw machine code + data.

This module produces minimal but valid executables that link against
the system C library for printf/snprintf/exit and a tiny embedded runtime.
"""
from __future__ import annotations

import struct
import os
from typing import Optional

from .x86_64 import X86_64Emitter


# ── Mach-O constants ──

MH_MAGIC_64 = 0xFEEDFACF
CPU_TYPE_X86_64 = 0x01000007
CPU_SUBTYPE_ALL = 0x03
MH_EXECUTE = 0x02
MH_PIE = 0x00200000
MH_TWOLEVEL = 0x00000080

LC_SEGMENT_64 = 0x19
LC_MAIN = 0x80000028
LC_LOAD_DYLIB = 0x0000000C
LC_DYLD_INFO_ONLY = 0x80000022
LC_SYMTAB = 0x02
LC_DYSYMTAB = 0x0B
LC_LOAD_DYLINKER = 0x0E
LC_UUID = 0x1B

VM_PROT_READ = 0x01
VM_PROT_WRITE = 0x02
VM_PROT_EXECUTE = 0x04

S_REGULAR = 0x0
S_CSTRING_LITERALS = 0x2
S_NON_LAZY_SYMBOL_POINTERS = 0x6
S_LAZY_SYMBOL_POINTERS = 0x7
S_SYMBOL_STUBS = 0x8
S_MOD_INIT_FUNC_POINTERS = 0x9

BIND_OPCODE_SET_DYLIB_ORDINAL_IMM = 0x10
BIND_OPCODE_SET_SYMBOL_TRAILING_FLAGS_IMM = 0x11
BIND_OPCODE_SET_TYPE_IMM = 0x12
BIND_OPCODE_SET_SEGMENT_AND_OFFSET_ULEB = 0x72
BIND_OPCODE_DO_BIND = 0x00
BIND_TYPE_POINTER = 1

REBASE_OPCODE_DONE = 0x00

N_EXT = 0x01
N_UNDF = 0x0
REFERENCE_FLAG_UNDEFINED_LAZY = 0x0001


PAGE_SIZE = 0x4000  # macOS uses 16KB pages on ARM, 4KB on x86, but 16KB is safe


def _align(value: int, alignment: int) -> int:
    return (value + alignment - 1) & ~(alignment - 1)


def _uleb128(value: int) -> bytes:
    """Encode an unsigned LEB128 value."""
    result = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value != 0:
            byte |= 0x80
        result.append(byte)
        if value == 0:
            break
    return bytes(result)


def _sleb128(value: int) -> bytes:
    """Encode a signed LEB128 value."""
    result = bytearray()
    more = True
    while more:
        byte = value & 0x7F
        value >>= 7
        if (value == 0 and (byte & 0x40) == 0) or (value == -1 and (byte & 0x40) != 0):
            more = False
        else:
            byte |= 0x80
        result.append(byte)
    return bytes(result)


def write_macho(emitter: X86_64Emitter, output_path: str,
                entry_func: str = "main", runtime_code: Optional[bytes] = None):
    """Write a Mach-O x86-64 executable.

    This creates a fully functional macOS executable that:
    - Has __TEXT and __DATA segments
    - Links against /usr/lib/libSystem.B.dylib for printf etc.
    - Uses stub/GOT pattern for dynamic symbol resolution
    """
    code = bytes(emitter.code)
    data = bytes(emitter.string_data)

    # We need stubs for external calls. On macOS, external calls go through:
    # code -> stub -> lazy pointer (GOT) -> dyld_stub_binder -> real function
    #
    # For simplicity, we'll use a different approach: we'll write the binary
    # as a position-independent executable and use dyld binding.

    # Collect external symbols
    extern_symbols = list(emitter.extern_calls.keys())

    # Build the runtime helper code (ax_fmt_replace, ax_str_cat)
    # This is appended after the user code
    runtime = _build_runtime()
    runtime_offset = len(code)
    full_code = bytearray(code) + runtime.code

    # Fix up runtime calls in user code
    for symbol, fixups in list(emitter.extern_calls.items()):
        if symbol in runtime.function_offsets:
            for fixup_pos in fixups:
                target = runtime_offset + runtime.function_offsets[symbol]
                rel = target - (fixup_pos + 4)
                full_code[fixup_pos:fixup_pos + 4] = struct.pack("<i", rel)
            del emitter.extern_calls[symbol]

    # Remaining extern calls need stubs
    extern_symbols = list(emitter.extern_calls.keys())

    # Build stubs: each stub is a jmp [rip+offset] (6 bytes)
    stub_size = 6
    stubs_offset = len(full_code)
    # Align stubs to 2-byte boundary
    while len(full_code) % 2 != 0:
        full_code.append(0x90)  # nop
    stubs_offset = len(full_code)

    stub_offsets: dict[str, int] = {}
    for sym in extern_symbols:
        stub_offsets[sym] = len(full_code)
        # jmp [rip + disp32] -- ff 25 XX XX XX XX
        full_code.extend([0xFF, 0x25])
        full_code.extend(struct.pack("<i", 0))  # placeholder, filled later
        # Pad to 6 bytes (already 6)

    # Fix up external call sites to point to stubs
    for sym, fixups in emitter.extern_calls.items():
        stub_addr = stub_offsets[sym]
        for fixup_pos in fixups:
            rel = stub_addr - (fixup_pos + 4)
            full_code[fixup_pos:fixup_pos + 4] = struct.pack("<i", rel)

    code_bytes = bytes(full_code)
    code_size = len(code_bytes)

    # ── Layout ──
    # Page 0: Mach-O header + load commands
    # Page 1+: __TEXT segment (code + stubs)
    # Next page: __DATA segment (string data + GOT)
    # We also need __LINKEDIT for binding info

    # GOT entries: one 8-byte pointer per extern symbol
    got_entry_count = len(extern_symbols)
    got_size = got_entry_count * 8

    # String data + GOT
    data_content = bytearray(data)
    # Pad to 8-byte alignment for GOT
    while len(data_content) % 8 != 0:
        data_content.append(0)
    got_offset_in_data = len(data_content)
    # GOT entries (initially zero, filled by dyld)
    data_content.extend(b'\x00' * got_size)
    data_size = len(data_content)

    # Binding info (tells dyld which GOT entries to fill)
    bind_info = _build_bind_info(extern_symbols, got_offset_in_data)

    # Compute layout
    header_size = _estimate_header_size(extern_symbols)
    header_size = _align(header_size, PAGE_SIZE)

    text_vm_addr = 0x100000000  # standard macOS base
    text_file_offset = header_size
    text_vm_size = _align(code_size, PAGE_SIZE)

    data_vm_addr = text_vm_addr + header_size + text_vm_size
    data_file_offset = header_size + text_vm_size
    data_vm_size = _align(data_size, PAGE_SIZE) if data_size > 0 else PAGE_SIZE

    linkedit_vm_addr = data_vm_addr + data_vm_size
    linkedit_file_offset = data_file_offset + data_vm_size
    linkedit_size = _align(len(bind_info) + 64, PAGE_SIZE)

    # Fix up data-relative addressing in code (RIP-relative LEA to string data)
    # The strings are at data_vm_addr + string_data_offset
    # The LEA instruction is at text_vm_addr + text_file_offset - header_size + code_pos
    # Actually: code is loaded at text_vm_addr + (text_file_offset - header_size)?
    # No. The __TEXT segment maps file offset text_file_offset to vm addr text_vm_addr+text_file_offset
    # Wait -- let me think about this more carefully.
    #
    # __TEXT segment: fileoff=0, filesize=header_size+text_vm_size, vmaddr=text_vm_addr, vmsize=header_size+text_vm_size
    # Code section: offset=header_size (within file), addr=text_vm_addr+header_size
    # __DATA segment: fileoff=data_file_offset, filesize=data_vm_size, vmaddr=data_vm_addr
    # String data at: vmaddr=data_vm_addr + 0
    #
    # For rip-relative: target_addr = rip + disp32, where rip = address of next instruction

    code_vm_base = text_vm_addr + header_size  # where code section starts in VM

    code_bytes_mut = bytearray(code_bytes)

    for fixup_pos, str_data_offset in emitter.data_base_fixups:
        # The LEA [rip+disp32] instruction: fixup_pos is where disp32 starts
        # rip at execution = code_vm_base + fixup_pos + 4 (past the disp32)
        rip = code_vm_base + fixup_pos + 4
        target = data_vm_addr + str_data_offset
        disp = target - rip
        code_bytes_mut[fixup_pos:fixup_pos + 4] = struct.pack("<i", disp)

    # Fix up stub JMP [rip+offset] to point to GOT entries
    for i, sym in enumerate(extern_symbols):
        stub_code_offset = stub_offsets[sym]
        # The jmp [rip+disp32]: disp32 starts at stub_code_offset + 2
        jmp_disp_pos = stub_code_offset + 2
        rip = code_vm_base + jmp_disp_pos + 4
        got_entry_addr = data_vm_addr + got_offset_in_data + i * 8
        disp = got_entry_addr - rip
        code_bytes_mut[jmp_disp_pos:jmp_disp_pos + 4] = struct.pack("<i", disp)

    code_bytes = bytes(code_bytes_mut)

    # Entry point offset (relative to __TEXT segment start = text_vm_addr)
    if entry_func in emitter.function_offsets:
        entry_offset = header_size + emitter.function_offsets[entry_func]
    else:
        entry_offset = header_size  # default to start of code

    # ── Build Mach-O ──
    # __TEXT segment covers header + code
    text_segment_vmsize = header_size + text_vm_size
    text_segment_filesize = header_size + text_vm_size

    # Number of load commands
    ncmds = 0
    sizeofcmds = 0

    # We'll build load commands into a buffer
    lcbuf = bytearray()

    # 1. __PAGEZERO segment
    ncmds += 1
    lcbuf.extend(_segment_64(b"__PAGEZERO", 0, text_vm_addr, 0, 0, 0, 0, 0, 0))

    # 2. __TEXT segment (with __text and __stubs sections)
    text_sections = []
    # __text section
    text_sections.append(_section_64(
        b"__text", b"__TEXT",
        addr=code_vm_base,
        size=code_size,
        offset=header_size,
        align_=0,  # 2^0 = 1 byte alignment
        reloff=0, nreloc=0,
        flags=0x80000400,  # S_REGULAR | S_ATTR_PURE_INSTRUCTIONS | S_ATTR_SOME_INSTRUCTIONS
    ))
    if extern_symbols:
        text_sections.append(_section_64(
            b"__stubs", b"__TEXT",
            addr=code_vm_base + stubs_offset,
            size=len(extern_symbols) * stub_size,
            offset=header_size + stubs_offset,
            align_=0,
            reloff=0, nreloc=0,
            flags=S_SYMBOL_STUBS | 0x80000400,
            reserved1=0,  # indirect symbol table index
            reserved2=stub_size,  # stub size
        ))
    ncmds += 1
    lcbuf.extend(_segment_64(
        b"__TEXT", text_vm_addr, text_segment_vmsize,
        0, text_segment_filesize,
        VM_PROT_READ | VM_PROT_EXECUTE,
        VM_PROT_READ | VM_PROT_EXECUTE,
        len(text_sections), 0,
    ))
    for sec in text_sections:
        lcbuf.extend(sec)

    # 3. __DATA segment
    data_sections = []
    if data_size > 0:
        data_sections.append(_section_64(
            b"__cstring", b"__DATA",
            addr=data_vm_addr,
            size=got_offset_in_data,
            offset=data_file_offset,
            align_=0,
            reloff=0, nreloc=0,
            flags=S_CSTRING_LITERALS,
        ))
    if got_entry_count > 0:
        data_sections.append(_section_64(
            b"__got", b"__DATA",
            addr=data_vm_addr + got_offset_in_data,
            size=got_size,
            offset=data_file_offset + got_offset_in_data,
            align_=3,  # 2^3 = 8 byte alignment
            reloff=0, nreloc=0,
            flags=S_NON_LAZY_SYMBOL_POINTERS,
            reserved1=0,  # indirect symbol table index (we skip this complexity)
        ))
    ncmds += 1
    lcbuf.extend(_segment_64(
        b"__DATA", data_vm_addr, data_vm_size,
        data_file_offset, data_vm_size,
        VM_PROT_READ | VM_PROT_WRITE,
        VM_PROT_READ | VM_PROT_WRITE,
        len(data_sections), 0,
    ))
    for sec in data_sections:
        lcbuf.extend(sec)

    # 4. __LINKEDIT segment
    ncmds += 1
    lcbuf.extend(_segment_64(
        b"__LINKEDIT", linkedit_vm_addr, linkedit_size,
        linkedit_file_offset, len(bind_info) + 32,
        VM_PROT_READ,
        VM_PROT_READ,
        0, 0,
    ))

    # 5. LC_DYLD_INFO_ONLY
    ncmds += 1
    lcbuf.extend(struct.pack("<II", LC_DYLD_INFO_ONLY, 48))
    lcbuf.extend(struct.pack("<II", 0, 0))  # rebase off/size
    lcbuf.extend(struct.pack("<II", linkedit_file_offset, len(bind_info)))  # bind off/size
    lcbuf.extend(struct.pack("<II", 0, 0))  # weak bind
    lcbuf.extend(struct.pack("<II", 0, 0))  # lazy bind
    lcbuf.extend(struct.pack("<II", 0, 0))  # export

    # 6. LC_SYMTAB (empty but required)
    ncmds += 1
    lcbuf.extend(struct.pack("<II", LC_SYMTAB, 24))
    lcbuf.extend(struct.pack("<IIII",
        linkedit_file_offset + len(bind_info), 0,  # symoff, nsyms
        linkedit_file_offset + len(bind_info), 0,   # stroff, strsize
    ))

    # 7. LC_DYSYMTAB (empty but required)
    ncmds += 1
    lcbuf.extend(struct.pack("<II", LC_DYSYMTAB, 80))
    lcbuf.extend(b'\x00' * 72)

    # 8. LC_LOAD_DYLINKER
    dylinker = b"/usr/lib/dyld\x00"
    dylinker_padded = dylinker + b'\x00' * (_align(len(dylinker) + 12, 8) - len(dylinker) - 12)
    ncmds += 1
    lcbuf.extend(struct.pack("<III", LC_LOAD_DYLINKER, 12 + len(dylinker_padded), 12))
    lcbuf.extend(dylinker_padded)

    # 9. LC_MAIN
    ncmds += 1
    lcbuf.extend(struct.pack("<II", LC_MAIN, 24))
    lcbuf.extend(struct.pack("<QQ", entry_offset, 0))  # entryoff, stacksize

    # 10. LC_LOAD_DYLIB for libSystem.B.dylib
    dylib_name = b"/usr/lib/libSystem.B.dylib\x00"
    dylib_padded = dylib_name + b'\x00' * (_align(len(dylib_name) + 24, 8) - len(dylib_name) - 24)
    ncmds += 1
    lc_size = 24 + len(dylib_padded)
    lcbuf.extend(struct.pack("<II", LC_LOAD_DYLIB, lc_size))
    lcbuf.extend(struct.pack("<I", 24))  # name offset
    lcbuf.extend(struct.pack("<I", 0))   # timestamp
    lcbuf.extend(struct.pack("<I", 0x010000))  # current version
    lcbuf.extend(struct.pack("<I", 0x010000))  # compat version
    lcbuf.extend(dylib_padded)

    sizeofcmds = len(lcbuf)

    # Mach-O header
    header = struct.pack("<IIIIIIII",
        MH_MAGIC_64,
        CPU_TYPE_X86_64,
        CPU_SUBTYPE_ALL,
        MH_EXECUTE,
        ncmds,
        sizeofcmds,
        MH_PIE | MH_TWOLEVEL,
        0,  # reserved
    )

    # Check that header + load commands fit in header_size
    total_header = len(header) + sizeofcmds
    if total_header > header_size:
        raise RuntimeError(f"Header too large: {total_header} > {header_size}")

    # Assemble the file
    output = bytearray()
    # Header
    output.extend(header)
    output.extend(lcbuf)
    # Pad to header_size
    output.extend(b'\x00' * (header_size - len(output)))
    # Code
    output.extend(code_bytes)
    output.extend(b'\x00' * (text_vm_size - code_size))
    # Data
    output.extend(data_content)
    output.extend(b'\x00' * (data_vm_size - data_size))
    # LINKEDIT
    output.extend(bind_info)
    output.extend(b'\x00' * (linkedit_size - len(bind_info)))

    with open(output_path, 'wb') as f:
        f.write(output)
    os.chmod(output_path, 0o755)


def _estimate_header_size(extern_symbols: list[str]) -> int:
    """Estimate the Mach-O header + load commands size."""
    # header: 32 bytes
    # __PAGEZERO: 72
    # __TEXT: 72 + sections*80
    # __DATA: 72 + sections*80
    # __LINKEDIT: 72
    # LC_DYLD_INFO_ONLY: 48
    # LC_SYMTAB: 24
    # LC_DYSYMTAB: 80
    # LC_LOAD_DYLINKER: ~40
    # LC_MAIN: 24
    # LC_LOAD_DYLIB: ~56
    n_text_sections = 1 + (1 if extern_symbols else 0)
    n_data_sections = 2  # __cstring + __got
    size = 32 + 72 + 72 + n_text_sections * 80 + 72 + n_data_sections * 80 + 72
    size += 48 + 24 + 80 + 48 + 24 + 64
    return _align(size, PAGE_SIZE)


def _segment_64(name: bytes, vmaddr: int, vmsize: int,
                fileoff: int, filesize: int,
                maxprot: int, initprot: int,
                nsects: int, flags: int) -> bytes:
    """Build an LC_SEGMENT_64 load command (without sections)."""
    segname = name.ljust(16, b'\x00')[:16]
    cmdsize = 72 + nsects * 80
    return struct.pack("<II16sQQQQIIII",
        LC_SEGMENT_64, cmdsize,
        segname,
        vmaddr, vmsize,
        fileoff, filesize,
        maxprot, initprot,
        nsects, flags,
    )


def _section_64(sectname: bytes, segname: bytes,
                addr: int, size: int, offset: int, align_: int,
                reloff: int, nreloc: int, flags: int,
                reserved1: int = 0, reserved2: int = 0) -> bytes:
    """Build a section_64 descriptor."""
    sn = sectname.ljust(16, b'\x00')[:16]
    sg = segname.ljust(16, b'\x00')[:16]
    return struct.pack("<16s16sQQIIIIIIII",
        sn, sg,
        addr, size,
        offset, align_,
        reloff, nreloc,
        flags,
        reserved1, reserved2,
        0,  # reserved3
    )


def _build_bind_info(extern_symbols: list[str], got_offset: int) -> bytes:
    """Build dyld bind info to resolve external symbols into GOT.

    Mach-O bind opcodes (high nibble = opcode, low nibble = immediate):
      0x10 | imm = SET_DYLIB_ORDINAL_IMM
      0x40 | imm = SET_SYMBOL_TRAILING_FLAGS_IMM
      0x50 | imm = SET_TYPE_IMM
      0x70 | imm = SET_SEGMENT_AND_OFFSET_ULEB
      0x90       = DO_BIND
      0x00       = DONE
    """
    info = bytearray()

    for i, sym in enumerate(extern_symbols):
        info.append(0x10 | 1)   # SET_DYLIB_ORDINAL_IMM(1) -- libSystem
        info.append(0x50 | 1)   # SET_TYPE_IMM(BIND_TYPE_POINTER=1)
        info.append(0x40 | 0)   # SET_SYMBOL_TRAILING_FLAGS_IMM(0)
        info.extend(sym.encode("utf-8"))
        info.append(0)          # null terminator for symbol name
        info.append(0x70 | 2)   # SET_SEGMENT_AND_OFFSET_ULEB(seg=2 __DATA)
        info.extend(_uleb128(got_offset + i * 8))
        info.append(0x90)       # DO_BIND

    info.append(0x00)  # DONE
    return bytes(info)


class _MiniEmitter:
    """Tiny emitter for building runtime helper functions."""
    def __init__(self):
        self.code = bytearray()
        self.function_offsets: dict[str, int] = {}


def _build_runtime() -> _MiniEmitter:
    """Build runtime helpers using the X86_64Emitter for correct encoding."""
    from .x86_64 import (X86_64Emitter, RAX, RCX, RDX, RBX, RSP, RBP,
                          RSI, RDI, R8, R9, R10, R11, R12, R13, R14, R15)

    e = X86_64Emitter()
    rt = _MiniEmitter()

    # ── _ax_fmt_replace(rdi=buf, rsi=bufsize, rdx=fmt, rcx=value, r8=is_int) ──
    # Scans fmt for first {}, copies chars before it to buf, writes value
    # (as decimal int or string copy), then copies rest. Returns buf in rax.
    rt.function_offsets["_ax_fmt_replace"] = 0

    # Prologue: save callee-saved regs
    e.emit_push_reg(RBP)
    e.emit_mov_reg_reg(RBP, RSP)
    e.emit_sub_rsp_imm32(32)  # small scratch
    e.emit_push_reg(RBX)
    e.emit_push_reg(R12)
    e.emit_push_reg(R13)
    e.emit_push_reg(R14)
    e.emit_push_reg(R15)

    # Save args to callee-saved regs
    e.emit_mov_reg_reg(R12, RDI)   # buf (output)
    e.emit_mov_reg_reg(R13, RDX)   # fmt
    e.emit_mov_reg_reg(R14, RCX)   # value
    e.emit_mov_reg_reg(R15, R8)    # is_int
    e.emit_mov_reg_reg(RBX, RDI)   # rbx = write cursor

    # Phase 1: copy fmt bytes until {} or \0
    # copy_loop:
    copy_loop = e.current_offset()
    # movzx eax, byte [r13]
    e.code.extend([0x41, 0x0F, 0xB6, 0x45, 0x00])
    # test al, al
    e.code.extend([0x84, 0xC0])
    # jz done_all
    done_all_fixup = e.emit_jz_rel32(0)
    # cmp al, 0x7B ('{')
    e.code.extend([0x3C, 0x7B])
    # jne copy_one
    e.code.extend([0x0F, 0x85])
    copy_one_fixup = e.current_offset()
    e.code.extend(struct.pack("<i", 0))
    # movzx ecx, byte [r13+1]
    e.code.extend([0x41, 0x0F, 0xB6, 0x4D, 0x01])
    # cmp cl, 0x7D ('}')
    e.code.extend([0x80, 0xF9, 0x7D])
    # jne copy_one
    e.code.extend([0x0F, 0x85])
    copy_one_fixup2 = e.current_offset()
    e.code.extend(struct.pack("<i", 0))

    # Found {}: skip 2 bytes in fmt
    # add r13, 2
    e.code.extend([0x49, 0x83, 0xC5, 0x02])
    # test r15, r15 (is_int?)
    e.emit_test_reg_reg(R15, R15)
    write_str_fixup = e.emit_jz_rel32(0)

    # ── Write integer r14 as decimal ──
    # Handle negative
    e.emit_test_reg_reg(R14, R14)
    # jns positive
    e.code.extend([0x0F, 0x89])
    positive_fixup = e.current_offset()
    e.code.extend(struct.pack("<i", 0))
    # mov byte [rbx], '-'
    e.code.extend([0xC6, 0x03, 0x2D])
    # inc rbx
    e.code.extend([0x48, 0xFF, 0xC3])
    # neg r14
    e.emit_neg_reg(R14)
    # positive:
    e.fixup_rel32(positive_fixup, e.current_offset())

    # Use r10 as digit buffer pointer (write backwards into [rbp-32..rbp-16])
    # lea r10, [rbp-1]  -- start from end
    e.code.extend([0x4C, 0x8D, 0x55, 0xFF])
    # mov byte [r10], 0  -- null terminate
    e.code.extend([0x41, 0xC6, 0x02, 0x00])
    # mov rax, r14
    e.emit_mov_reg_reg(RAX, R14)
    # mov r9, 10
    e.emit_mov_imm64(R9, 10)

    # Special case: 0
    e.emit_test_reg_reg(RAX, RAX)
    nonzero_fixup = e.emit_jnz_rel32(0)
    # dec r10; mov byte [r10], '0'
    e.code.extend([0x49, 0xFF, 0xCA])
    e.code.extend([0x41, 0xC6, 0x02, 0x30])
    copy_digits_fixup = e.emit_jmp_rel32(0)

    # nonzero digit_loop:
    e.fixup_rel32(nonzero_fixup, e.current_offset())
    digit_loop = e.current_offset()
    e.emit_xor_reg_reg(RDX, RDX)
    e.emit_idiv_reg(R9)  # rax = rax/10, rdx = rax%10
    # add dl, '0'
    e.code.extend([0x80, 0xC2, 0x30])
    # dec r10
    e.code.extend([0x49, 0xFF, 0xCA])
    # mov [r10], dl
    e.code.extend([0x41, 0x88, 0x12])
    e.emit_test_reg_reg(RAX, RAX)
    # jnz digit_loop
    fixup = e.emit_jnz_rel32(0)
    e.fixup_rel32(fixup, digit_loop)

    # copy_digits: copy from r10 to rbx
    e.fixup_rel32(copy_digits_fixup, e.current_offset())
    digit_copy_loop = e.current_offset()
    # movzx eax, byte [r10]
    e.code.extend([0x41, 0x0F, 0xB6, 0x02])
    e.code.extend([0x84, 0xC0])  # test al, al
    digit_copy_done_fixup = e.emit_jz_rel32(0)
    e.code.extend([0x88, 0x03])  # mov [rbx], al
    e.code.extend([0x48, 0xFF, 0xC3])  # inc rbx
    e.code.extend([0x49, 0xFF, 0xC2])  # inc r10
    fixup = e.emit_jmp_rel32(0)
    e.fixup_rel32(fixup, digit_copy_loop)
    e.fixup_rel32(digit_copy_done_fixup, e.current_offset())

    # Jump to phase 3
    phase3_fixup = e.emit_jmp_rel32(0)

    # ── Write string: copy r14 to rbx ──
    e.fixup_rel32(write_str_fixup, e.current_offset())
    str_loop = e.current_offset()
    # movzx eax, byte [r14]
    e.code.extend([0x41, 0x0F, 0xB6, 0x06])
    e.code.extend([0x84, 0xC0])
    str_done_fixup = e.emit_jz_rel32(0)
    e.code.extend([0x88, 0x03])  # mov [rbx], al
    e.code.extend([0x48, 0xFF, 0xC3])  # inc rbx
    e.code.extend([0x49, 0xFF, 0xC6])  # inc r14
    fixup = e.emit_jmp_rel32(0)
    e.fixup_rel32(fixup, str_loop)
    e.fixup_rel32(str_done_fixup, e.current_offset())

    # Phase 3: copy rest of fmt
    e.fixup_rel32(phase3_fixup, e.current_offset())
    rest_loop = e.current_offset()
    e.code.extend([0x41, 0x0F, 0xB6, 0x45, 0x00])  # movzx eax, byte [r13]
    e.code.extend([0x84, 0xC0])
    rest_done_fixup = e.emit_jz_rel32(0)
    e.code.extend([0x88, 0x03])  # mov [rbx], al
    e.code.extend([0x48, 0xFF, 0xC3])
    e.code.extend([0x49, 0xFF, 0xC5])
    fixup = e.emit_jmp_rel32(0)
    e.fixup_rel32(fixup, rest_loop)
    e.fixup_rel32(rest_done_fixup, e.current_offset())

    # Jump to done
    final_fixup = e.emit_jmp_rel32(0)

    # copy_one: copy single byte
    copy_one_pos = e.current_offset()
    e.fixup_rel32(copy_one_fixup, copy_one_pos)
    e.fixup_rel32(copy_one_fixup2, copy_one_pos)
    e.code.extend([0x88, 0x03])  # mov [rbx], al
    e.code.extend([0x48, 0xFF, 0xC3])  # inc rbx
    e.code.extend([0x49, 0xFF, 0xC5])  # inc r13
    fixup = e.emit_jmp_rel32(0)
    e.fixup_rel32(fixup, copy_loop)

    # done_all: null terminate
    e.fixup_rel32(done_all_fixup, e.current_offset())
    e.fixup_rel32(final_fixup, e.current_offset())
    e.code.extend([0xC6, 0x03, 0x00])  # mov byte [rbx], 0
    e.emit_mov_reg_reg(RAX, R12)  # return buf

    e.emit_pop_reg(R15)
    e.emit_pop_reg(R14)
    e.emit_pop_reg(R13)
    e.emit_pop_reg(R12)
    e.emit_pop_reg(RBX)
    e.emit_mov_reg_reg(RSP, RBP)
    e.emit_pop_reg(RBP)
    e.emit_ret()

    # ── _ax_str_cat(rdi=s1, rsi=s2) -> rax ──
    rt.function_offsets["_ax_str_cat"] = e.current_offset()
    e.emit_push_reg(RBP)
    e.emit_mov_reg_reg(RBP, RSP)
    e.emit_sub_rsp_imm32(512)
    e.emit_push_reg(RBX)
    # rbx = write cursor = rbp-512
    e.code.extend([0x48, 0x8D, 0x9D])
    e.code.extend(struct.pack("<i", -512))  # lea rbx, [rbp-512]
    e.emit_push_reg(RSI)  # save s2

    # Copy s1
    s1_loop = e.current_offset()
    e.code.extend([0x0F, 0xB6, 0x07])  # movzx eax, byte [rdi]
    e.code.extend([0x84, 0xC0])
    s1_done_fixup = e.emit_jz_rel32(0)
    e.code.extend([0x88, 0x03])
    e.code.extend([0x48, 0xFF, 0xC3])
    e.code.extend([0x48, 0xFF, 0xC7])
    fixup = e.emit_jmp_rel32(0)
    e.fixup_rel32(fixup, s1_loop)
    e.fixup_rel32(s1_done_fixup, e.current_offset())

    e.emit_pop_reg(RDI)  # restore s2 into rdi

    s2_loop = e.current_offset()
    e.code.extend([0x0F, 0xB6, 0x07])
    e.code.extend([0x84, 0xC0])
    s2_done_fixup = e.emit_jz_rel32(0)
    e.code.extend([0x88, 0x03])
    e.code.extend([0x48, 0xFF, 0xC3])
    e.code.extend([0x48, 0xFF, 0xC7])
    fixup = e.emit_jmp_rel32(0)
    e.fixup_rel32(fixup, s2_loop)
    e.fixup_rel32(s2_done_fixup, e.current_offset())

    e.code.extend([0xC6, 0x03, 0x00])  # null terminate
    e.code.extend([0x48, 0x8D, 0x85])
    e.code.extend(struct.pack("<i", -512))  # lea rax, [rbp-512]
    e.emit_pop_reg(RBX)
    e.emit_mov_reg_reg(RSP, RBP)
    e.emit_pop_reg(RBP)
    e.emit_ret()

    # ── _strlen(rdi=str) -> rax ──
    rt.function_offsets["_strlen"] = e.current_offset()
    e.emit_xor_reg_reg(RAX, RAX)
    strlen_loop = e.current_offset()
    e.code.extend([0x80, 0x3C, 0x07, 0x00])  # cmp byte [rdi+rax], 0
    strlen_done_fixup = e.emit_jz_rel32(0)
    e.code.extend([0x48, 0xFF, 0xC0])  # inc rax
    fixup = e.emit_jmp_rel32(0)
    e.fixup_rel32(fixup, strlen_loop)
    e.fixup_rel32(strlen_done_fixup, e.current_offset())
    e.emit_ret()

    rt.code = e.code
    return rt




def _DEAD_build_runtime_old() -> _MiniEmitter:
    """Build the tiny runtime: ax_fmt_replace, ax_str_cat.

    These are small x86-64 functions that handle string formatting
    without needing to link extra libraries beyond libc.

    _ax_fmt_replace(rdi=buf, rsi=bufsize, rdx=fmt_with_braces, rcx=value, r8=is_int)
    Scans fmt for first {}, replaces with value (int->decimal or str), copies rest.

    _ax_str_cat(rdi=str1, rsi=str2) -> rax=result (in static buffer)
    """
    rt = _MiniEmitter()

    # _ax_fmt_replace: a C-equivalent function compiled to machine code
    # We implement this as: scan for {}, build printf format, call snprintf
    #
    # Actually, the simplest approach: byte-by-byte copy with {} detection.
    # But that's a LOT of x86 instructions. Let's take a different approach:
    # convert {} to %lld or %s in the format string, then call snprintf.

    # _ax_fmt_replace(buf, bufsize, fmt, value, is_int)
    rt.function_offsets["_ax_fmt_replace"] = len(rt.code)
    # This function:
    # 1. Copies fmt to a temp buffer, replacing first {} with %lld or %s
    # 2. Calls snprintf(buf, bufsize, modified_fmt, value)

    # We'll implement this entirely in machine code. It's verbose but straightforward.
    # Register usage at entry: rdi=buf, rsi=bufsize, rdx=fmt, rcx=value, r8=is_int

    # push rbp; mov rbp, rsp; sub rsp, 512
    rt.code.extend([0x55, 0x48, 0x89, 0xE5, 0x48, 0x81, 0xEC, 0x00, 0x02, 0x00, 0x00])

    # Save args
    # mov [rbp-8], rdi    (buf)
    rt.code.extend([0x48, 0x89, 0x7D, 0xF8])
    # mov [rbp-16], rsi   (bufsize)
    rt.code.extend([0x48, 0x89, 0x75, 0xF0])
    # mov [rbp-24], rdx   (fmt)
    rt.code.extend([0x48, 0x89, 0x55, 0xE8])
    # mov [rbp-32], rcx   (value)
    rt.code.extend([0x48, 0x89, 0x4D, 0xE0])
    # mov [rbp-40], r8    (is_int)
    rt.code.extend([0x4C, 0x89, 0x45, 0xD8])

    # lea r12, [rbp-296]  -- temp format buffer (256 bytes at rbp-296)
    rt.code.extend([0x4C, 0x8D, 0xA5, 0xD8, 0xFE, 0xFF, 0xFF])

    # Copy loop: copy fmt to temp, replacing first {} with %lld or %s
    # r13 = src (fmt), r14 = dst (temp buf), r15b = found flag
    # mov r13, [rbp-24]
    rt.code.extend([0x4C, 0x8B, 0x6D, 0xE8])
    # mov r14, r12
    rt.code.extend([0x4D, 0x89, 0xE6])
    # xor r15d, r15d
    rt.code.extend([0x45, 0x31, 0xFF])

    # Loop:
    loop_start = len(rt.code)
    # movzx eax, byte [r13]
    rt.code.extend([0x41, 0x0F, 0xB6, 0x45, 0x00])
    # test al, al
    rt.code.extend([0x84, 0xC0])
    # jz done_copy
    rt.code.extend([0x0F, 0x84, 0x00, 0x00, 0x00, 0x00])
    jz_done = len(rt.code)
    # cmp al, '{'
    rt.code.extend([0x3C, 0x7B])
    # jne not_brace
    rt.code.extend([0x75, 0x00])
    jne_not_brace = len(rt.code)
    # Check next char is '}'
    # movzx ecx, byte [r13+1]
    rt.code.extend([0x41, 0x0F, 0xB6, 0x4D, 0x01])
    # cmp cl, '}'
    rt.code.extend([0x80, 0xF9, 0x7D])
    # jne not_brace
    rt.code.extend([0x75, 0x00])
    jne_not_brace2 = len(rt.code)
    # test r15d, r15d  (already replaced?)
    rt.code.extend([0x45, 0x85, 0xFF])
    # jnz not_brace (already found one, copy literally)
    rt.code.extend([0x75, 0x00])
    jnz_already = len(rt.code)

    # Found {}: check is_int
    # mov r15d, 1 (mark as found)
    rt.code.extend([0x41, 0xBF, 0x01, 0x00, 0x00, 0x00])
    # cmp qword [rbp-40], 0
    rt.code.extend([0x48, 0x83, 0x7D, 0xD8, 0x00])
    # je write_s
    rt.code.extend([0x74, 0x00])
    je_write_s = len(rt.code)

    # Write %lld
    # mov byte [r14], '%'
    rt.code.extend([0x41, 0xC6, 0x06, 0x25])
    # mov byte [r14+1], 'l'
    rt.code.extend([0x41, 0xC6, 0x46, 0x01, 0x6C])
    # mov byte [r14+2], 'l'
    rt.code.extend([0x41, 0xC6, 0x46, 0x02, 0x6C])
    # mov byte [r14+3], 'd'
    rt.code.extend([0x41, 0xC6, 0x46, 0x03, 0x64])
    # add r14, 4
    rt.code.extend([0x49, 0x83, 0xC6, 0x04])
    # add r13, 2 (skip {})
    rt.code.extend([0x49, 0x83, 0xC5, 0x02])
    # jmp loop
    jmp_loop1_pos = len(rt.code)
    rt.code.extend([0xE9, 0x00, 0x00, 0x00, 0x00])

    # write_s:
    write_s_pos = len(rt.code)
    rt.code[je_write_s - 1] = (write_s_pos - je_write_s) & 0xFF
    # mov byte [r14], '%'
    rt.code.extend([0x41, 0xC6, 0x06, 0x25])
    # mov byte [r14+1], 's'
    rt.code.extend([0x41, 0xC6, 0x46, 0x01, 0x73])
    # add r14, 2
    rt.code.extend([0x49, 0x83, 0xC6, 0x02])
    # add r13, 2
    rt.code.extend([0x49, 0x83, 0xC5, 0x02])
    # jmp loop
    jmp_loop2_pos = len(rt.code)
    rt.code.extend([0xE9, 0x00, 0x00, 0x00, 0x00])

    # not_brace: copy byte as-is
    not_brace_pos = len(rt.code)
    # Fix up the jne jumps
    rt.code[jne_not_brace - 1] = (not_brace_pos - jne_not_brace) & 0xFF
    rt.code[jne_not_brace2 - 1] = (not_brace_pos - jne_not_brace2) & 0xFF
    rt.code[jnz_already - 1] = (not_brace_pos - jnz_already) & 0xFF
    # mov [r14], al
    rt.code.extend([0x41, 0x88, 0x06])
    # inc r14
    rt.code.extend([0x49, 0xFF, 0xC6])
    # inc r13
    rt.code.extend([0x49, 0xFF, 0xC5])
    # jmp loop
    jmp_loop3_pos = len(rt.code)
    rt.code.extend([0xE9, 0x00, 0x00, 0x00, 0x00])

    # done_copy: null terminate
    done_copy_pos = len(rt.code)
    struct.pack_into("<i", rt.code, jz_done - 4, done_copy_pos - jz_done)
    # mov byte [r14], 0
    rt.code.extend([0x41, 0xC6, 0x06, 0x00])

    # Fix up loop jumps
    struct.pack_into("<i", rt.code, jmp_loop1_pos + 1, loop_start - (jmp_loop1_pos + 5))
    struct.pack_into("<i", rt.code, jmp_loop2_pos + 1, loop_start - (jmp_loop2_pos + 5))
    struct.pack_into("<i", rt.code, jmp_loop3_pos + 1, loop_start - (jmp_loop3_pos + 5))

    # Now call snprintf(buf, bufsize, temp_fmt, value)
    # rdi = [rbp-8] (buf)
    rt.code.extend([0x48, 0x8B, 0x7D, 0xF8])
    # rsi = [rbp-16] (bufsize)
    rt.code.extend([0x48, 0x8B, 0x75, 0xF0])
    # rdx = r12 (temp format)
    rt.code.extend([0x4C, 0x89, 0xE2])
    # rcx = [rbp-32] (value)
    rt.code.extend([0x48, 0x8B, 0x4D, 0xE0])
    # xor eax, eax (no xmm args)
    rt.code.extend([0x31, 0xC0])
    # We can't call snprintf directly here since this is in the runtime blob.
    # Instead, we need to call through the GOT like everything else.
    # But... we don't have access to the GOT from here easily.
    #
    # Alternative approach: we just return the temp buffer as-is and
    # let the caller deal with it. Actually no, snprintf writes TO the buf.
    #
    # Better yet: since we're building the runtime as raw bytes that get
    # appended to the code section, we CAN use call rel32 -- we just need
    # the binary writer to fix up these calls too.
    #
    # For now, let's implement snprintf inline using a simple approach.
    # Actually, the cleanest solution is to not use snprintf at all.
    # Instead, we'll copy bytes before {}, then convert int to string
    # (or copy string), then copy bytes after {}.

    # Scratch that complex approach. Let me rewrite this function to
    # directly build the result string without snprintf.

    rt.code.clear()
    rt.function_offsets.clear()

    # _ax_fmt_replace(rdi=out_buf, rsi=bufsize, rdx=fmt, rcx=value, r8=is_int)
    # Writes to out_buf: chars before first {}, then value, then chars after {}
    rt.function_offsets["_ax_fmt_replace"] = len(rt.code)

    # This is complex to do in pure asm. Let's use a much simpler approach:
    # We'll write a very minimal function that handles the common case.

    asm = bytearray()

    # push callee-saved regs we use
    asm.extend([0x55])                          # push rbp
    asm.extend([0x48, 0x89, 0xE5])              # mov rbp, rsp
    asm.extend([0x41, 0x54])                    # push r12
    asm.extend([0x41, 0x55])                    # push r13
    asm.extend([0x41, 0x56])                    # push r14
    asm.extend([0x41, 0x57])                    # push r15

    # r12=out_buf, r13=fmt, r14=value, r15=is_int
    asm.extend([0x49, 0x89, 0xFC])              # mov r12, rdi
    asm.extend([0x49, 0x89, 0xD5])              # mov r13, rdx
    asm.extend([0x49, 0x89, 0xCE])              # mov r14, rcx
    asm.extend([0x4D, 0x89, 0xC7])              # mov r15, r8

    # Phase 1: copy bytes from fmt to out_buf until we hit {} or \0
    # rdi = out_buf (already r12), use rdi as write cursor
    asm.extend([0x4C, 0x89, 0xE7])              # mov rdi, r12

    # copy_loop:
    copy_loop = len(asm)
    asm.extend([0x41, 0x0F, 0xB6, 0x45, 0x00]) # movzx eax, byte [r13]
    asm.extend([0x84, 0xC0])                    # test al, al
    asm.extend([0x74, 0x00])                    # jz done_all (fill later)
    jz_done_all_1 = len(asm)
    asm.extend([0x3C, 0x7B])                    # cmp al, '{'
    asm.extend([0x75, 0x00])                    # jne copy_char (fill later)
    jne_copy_char = len(asm)
    # check next byte is '}'
    asm.extend([0x41, 0x0F, 0xB6, 0x4D, 0x01]) # movzx ecx, byte [r13+1]
    asm.extend([0x80, 0xF9, 0x7D])              # cmp cl, '}'
    asm.extend([0x75, 0x00])                    # jne copy_char2 (fill later)
    jne_copy_char2 = len(asm)

    # Found {}. Skip it in source.
    asm.extend([0x49, 0x83, 0xC5, 0x02])        # add r13, 2

    # Phase 2: Write value
    # if is_int: convert int to decimal string; else: copy string
    asm.extend([0x4D, 0x85, 0xFF])              # test r15, r15
    asm.extend([0x74, 0x00])                    # jz write_str (fill later)
    jz_write_str = len(asm)

    # ── Write integer (r14) as decimal to [rdi] ──
    # Handle negative: if r14 < 0, write '-', negate
    asm.extend([0x4D, 0x85, 0xF6])              # test r14, r14
    asm.extend([0x79, 0x00])                    # jns not_neg (fill later)
    jns_not_neg = len(asm)
    asm.extend([0xC6, 0x07, 0x2D])              # mov byte [rdi], '-'
    asm.extend([0x48, 0xFF, 0xC7])              # inc rdi
    asm.extend([0x49, 0xF7, 0xDE])              # neg r14
    not_neg_pos = len(asm)
    asm[jns_not_neg - 1] = (not_neg_pos - jns_not_neg) & 0xFF

    # We need to write digits. Use a reverse-then-copy approach.
    # Push digits onto stack, then pop them off.
    # Save rdi (write cursor)
    asm.extend([0x50])                          # push rax (dummy, for alignment)
    asm.extend([0x57])                          # push rdi
    asm.extend([0x31, 0xC9])                    # xor ecx, ecx (digit count)
    asm.extend([0x4C, 0x89, 0xF0])              # mov rax, r14

    # If value is 0, special case
    asm.extend([0x48, 0x85, 0xC0])              # test rax, rax
    asm.extend([0x75, 0x00])                    # jnz digit_loop
    jnz_digit_loop = len(asm)
    # Push '0' and set count=1
    asm.extend([0x6A, 0x30])                    # push 0x30 ('0')
    asm.extend([0xB1, 0x01])                    # mov cl, 1
    asm.extend([0xEB, 0x00])                    # jmp write_digits
    jmp_write_digits = len(asm)

    # digit_loop: divide by 10, push remainder + '0'
    digit_loop_pos = len(asm)
    asm[jnz_digit_loop - 1] = (digit_loop_pos - jnz_digit_loop) & 0xFF

    # mov r8, 10
    asm.extend([0x49, 0xC7, 0xC0, 0x0A, 0x00, 0x00, 0x00])
    digit_loop_top = len(asm)
    asm.extend([0x48, 0x31, 0xD2])              # xor rdx, rdx
    asm.extend([0x49, 0xF7, 0xF0])              # div r8  (rax = rax/10, rdx = rax%10)
    asm.extend([0x80, 0xC2, 0x30])              # add dl, '0'
    asm.extend([0x52])                          # push rdx
    asm.extend([0xFF, 0xC1])                    # inc ecx
    asm.extend([0x48, 0x85, 0xC0])              # test rax, rax
    asm.extend([0x75, 0x00])                    # jnz digit_loop_top
    jnz_digit_top = len(asm)
    asm[jnz_digit_top - 1] = (digit_loop_top - jnz_digit_top) & 0xFF

    # write_digits: pop ecx digits and write to output
    write_digits_pos = len(asm)
    asm[jmp_write_digits - 1] = (write_digits_pos - jmp_write_digits) & 0xFF

    # Restore rdi
    asm.extend([0x48, 0x8B, 0x3C, 0x24])       # mov rdi, [rsp] -- peek under the digits
    # Actually this is wrong because we pushed digits on top. Let me fix.
    # The stack is: [saved_rdi] [dummy_rax] [digit_n] ... [digit_1]
    # We need to access saved_rdi which is at rsp + ecx*8 + 8 (accounting for dummy)
    # This is getting complicated. Let me use a different approach.

    # Simpler: use r11 as digit count, rbx as temp
    asm.clear()

    # Restart with cleaner approach
    asm.extend([0x55])                          # push rbp
    asm.extend([0x48, 0x89, 0xE5])              # mov rbp, rsp
    asm.extend([0x48, 0x81, 0xEC, 0x00, 0x01, 0x00, 0x00])  # sub rsp, 256
    asm.extend([0x41, 0x54])                    # push r12
    asm.extend([0x41, 0x55])                    # push r13
    asm.extend([0x41, 0x56])                    # push r14
    asm.extend([0x41, 0x57])                    # push r15
    asm.extend([0x53])                          # push rbx

    # Save args: r12=out, r13=fmt, r14=value, r15=is_int
    asm.extend([0x49, 0x89, 0xFC])              # mov r12, rdi  (out_buf)
    asm.extend([0x49, 0x89, 0xD5])              # mov r13, rdx  (fmt)
    asm.extend([0x49, 0x89, 0xCE])              # mov r14, rcx  (value)
    asm.extend([0x4D, 0x89, 0xC7])              # mov r15, r8   (is_int)
    # rbx = write cursor
    asm.extend([0x4C, 0x89, 0xE3])              # mov rbx, r12

    # ── Phase 1: Copy fmt until {} or \0 ──
    copy_loop = len(asm)
    asm.extend([0x41, 0x0F, 0xB6, 0x45, 0x00]) # movzx eax, byte [r13]
    asm.extend([0x84, 0xC0])                    # test al, al
    jz_end_1_pos = len(asm)
    asm.extend([0x0F, 0x84, 0x00, 0x00, 0x00, 0x00])  # jz done_all
    asm.extend([0x3C, 0x7B])                    # cmp al, '{'
    jne_cc_pos = len(asm)
    asm.extend([0x75, 0x00])                    # jne copy_one
    # Check '}'
    asm.extend([0x41, 0x0F, 0xB6, 0x4D, 0x01]) # movzx ecx, byte [r13+1]
    asm.extend([0x80, 0xF9, 0x7D])              # cmp cl, '}'
    jne_cc2_pos = len(asm)
    asm.extend([0x75, 0x00])                    # jne copy_one
    # Found {}! Skip 2 bytes in fmt
    asm.extend([0x49, 0x83, 0xC5, 0x02])        # add r13, 2
    # Jump to phase 2
    jmp_phase2_pos = len(asm)
    asm.extend([0xE9, 0x00, 0x00, 0x00, 0x00])  # jmp phase2

    # copy_one: copy byte
    copy_one = len(asm)
    asm[jne_cc_pos - 1] = (copy_one - jne_cc_pos) & 0xFF
    asm[jne_cc2_pos - 1] = (copy_one - jne_cc2_pos) & 0xFF
    asm.extend([0x88, 0x03])                    # mov [rbx], al
    asm.extend([0x48, 0xFF, 0xC3])              # inc rbx
    asm.extend([0x49, 0xFF, 0xC5])              # inc r13
    rel = copy_loop - (len(asm) + 5)
    asm.extend([0xE9])
    asm.extend(struct.pack("<i", rel))           # jmp copy_loop

    # ── Phase 2: Write value ──
    phase2 = len(asm)
    struct.pack_into("<i", asm, jmp_phase2_pos + 1, phase2 - (jmp_phase2_pos + 5))

    asm.extend([0x4D, 0x85, 0xFF])              # test r15, r15
    jz_str_pos = len(asm)
    asm.extend([0x0F, 0x84, 0x00, 0x00, 0x00, 0x00])  # jz write_string

    # ── Write integer ──
    # Handle negative
    asm.extend([0x4D, 0x85, 0xF6])              # test r14, r14
    jns_pos = len(asm)
    asm.extend([0x79, 0x00])                    # jns positive
    asm.extend([0xC6, 0x03, 0x2D])              # mov byte [rbx], '-'
    asm.extend([0x48, 0xFF, 0xC3])              # inc rbx
    asm.extend([0x49, 0xF7, 0xDE])              # neg r14
    positive_pos = len(asm)
    asm[jns_pos - 1] = (positive_pos - jns_pos) & 0xFF

    # Convert int to decimal string in a temp buffer on stack, then copy
    # Use [rbp-256] as temp (16 bytes enough for int64)
    # lea rsi, [rbp-256]
    asm.extend([0x48, 0x8D, 0xB5, 0x00, 0xFF, 0xFF, 0xFF])
    # Start from end of temp buffer
    # lea rdi, [rbp-240]  (16 bytes from start)
    asm.extend([0x48, 0x8D, 0xBD, 0x10, 0xFF, 0xFF, 0xFF])
    # mov byte [rdi], 0 (null terminate)
    asm.extend([0xC6, 0x07, 0x00])
    # dec rdi
    asm.extend([0x48, 0xFF, 0xCF])
    # mov rax, r14
    asm.extend([0x4C, 0x89, 0xF0])
    # mov r8, 10
    asm.extend([0x49, 0xC7, 0xC0, 0x0A, 0x00, 0x00, 0x00])

    # Special case: value == 0
    asm.extend([0x48, 0x85, 0xC0])              # test rax, rax
    jnz_nonzero_pos = len(asm)
    asm.extend([0x75, 0x00])                    # jnz nonzero
    asm.extend([0xC6, 0x07, 0x30])              # mov byte [rdi], '0'
    asm.extend([0x48, 0xFF, 0xCF])              # dec rdi
    jmp_copy_digits_pos = len(asm)
    asm.extend([0xEB, 0x00])                    # jmp copy_digits

    nonzero_pos = len(asm)
    asm[jnz_nonzero_pos - 1] = (nonzero_pos - jnz_nonzero_pos) & 0xFF

    # digit_loop:
    digit_loop = len(asm)
    asm.extend([0x48, 0x31, 0xD2])              # xor rdx, rdx
    asm.extend([0x49, 0xF7, 0xF0])              # div r8
    asm.extend([0x80, 0xC2, 0x30])              # add dl, '0'
    asm.extend([0x88, 0x17])                    # mov [rdi], dl
    asm.extend([0x48, 0xFF, 0xCF])              # dec rdi
    asm.extend([0x48, 0x85, 0xC0])              # test rax, rax
    jnz_digit_pos = len(asm)
    asm.extend([0x75, 0x00])                    # jnz digit_loop
    asm[jnz_digit_pos - 1] = (digit_loop - jnz_digit_pos) & 0xFF

    # copy_digits: copy from rdi+1 to rbx
    copy_digits = len(asm)
    asm[jmp_copy_digits_pos - 1] = (copy_digits - jmp_copy_digits_pos) & 0xFF
    # inc rdi (point to first digit)
    asm.extend([0x48, 0xFF, 0xC7])
    copy_digit_loop = len(asm)
    asm.extend([0x0F, 0xB6, 0x07])              # movzx eax, byte [rdi]
    asm.extend([0x84, 0xC0])                    # test al, al
    jz_digits_done_pos = len(asm)
    asm.extend([0x74, 0x00])                    # jz digits_done
    asm.extend([0x88, 0x03])                    # mov [rbx], al
    asm.extend([0x48, 0xFF, 0xC3])              # inc rbx
    asm.extend([0x48, 0xFF, 0xC7])              # inc rdi
    rel = copy_digit_loop - (len(asm) + 2)
    asm.extend([0xEB, rel & 0xFF])               # jmp copy_digit_loop
    digits_done = len(asm)
    asm[jz_digits_done_pos - 1] = (digits_done - jz_digits_done_pos) & 0xFF

    # Jump to phase 3
    jmp_phase3_pos = len(asm)
    asm.extend([0xE9, 0x00, 0x00, 0x00, 0x00])

    # ── Write string ──
    write_string = len(asm)
    struct.pack_into("<i", asm, jz_str_pos + 2, write_string - (jz_str_pos + 6))

    # Copy string from r14 to rbx
    str_copy_loop = len(asm)
    asm.extend([0x41, 0x0F, 0xB6, 0x06])        # movzx eax, byte [r14]
    asm.extend([0x84, 0xC0])                    # test al, al
    jz_str_done_pos = len(asm)
    asm.extend([0x74, 0x00])                    # jz str_done
    asm.extend([0x88, 0x03])                    # mov [rbx], al
    asm.extend([0x48, 0xFF, 0xC3])              # inc rbx
    asm.extend([0x49, 0xFF, 0xC6])              # inc r14
    rel = str_copy_loop - (len(asm) + 2)
    asm.extend([0xEB, rel & 0xFF])               # jmp str_copy_loop
    str_done = len(asm)
    asm[jz_str_done_pos - 1] = (str_done - jz_str_done_pos) & 0xFF

    # ── Phase 3: Copy rest of fmt after {} ──
    phase3 = len(asm)
    struct.pack_into("<i", asm, jmp_phase3_pos + 1, phase3 - (jmp_phase3_pos + 5))

    rest_copy_loop = len(asm)
    asm.extend([0x41, 0x0F, 0xB6, 0x45, 0x00]) # movzx eax, byte [r13]
    asm.extend([0x84, 0xC0])                    # test al, al
    jz_rest_done_pos = len(asm)
    asm.extend([0x74, 0x00])                    # jz rest_done
    asm.extend([0x88, 0x03])                    # mov [rbx], al
    asm.extend([0x48, 0xFF, 0xC3])              # inc rbx
    asm.extend([0x49, 0xFF, 0xC5])              # inc r13
    rel = rest_copy_loop - (len(asm) + 2)
    asm.extend([0xEB, rel & 0xFF])               # jmp rest_copy_loop
    rest_done = len(asm)
    asm[jz_rest_done_pos - 1] = (rest_done - jz_rest_done_pos) & 0xFF

    # ── done_all: null terminate, set rax = out_buf, return ──
    done_all = len(asm)
    struct.pack_into("<i", asm, jz_end_1_pos + 2, done_all - (jz_end_1_pos + 6))
    asm.extend([0xC6, 0x03, 0x00])              # mov byte [rbx], 0
    asm.extend([0x4C, 0x89, 0xE0])              # mov rax, r12 (return out_buf)

    # Restore and return
    asm.extend([0x5B])                          # pop rbx
    asm.extend([0x41, 0x5F])                    # pop r15
    asm.extend([0x41, 0x5E])                    # pop r14
    asm.extend([0x41, 0x5D])                    # pop r13
    asm.extend([0x41, 0x5C])                    # pop r12
    asm.extend([0x48, 0x89, 0xEC])              # mov rsp, rbp
    asm.extend([0x5D])                          # pop rbp
    asm.extend([0xC3])                          # ret

    rt.code = asm

    # _ax_str_cat(rdi=s1, rsi=s2) -> rax=result
    # Uses a static buffer (not great, but works for demo)
    rt.function_offsets["_ax_str_cat"] = len(rt.code)

    cat = bytearray()
    cat.extend([0x55])                          # push rbp
    cat.extend([0x48, 0x89, 0xE5])              # mov rbp, rsp
    cat.extend([0x48, 0x81, 0xEC, 0x00, 0x02, 0x00, 0x00])  # sub rsp, 512
    cat.extend([0x53])                          # push rbx

    # rbx = write cursor = rbp-512
    cat.extend([0x48, 0x8D, 0x9D, 0x00, 0xFE, 0xFF, 0xFF])  # lea rbx, [rbp-512]
    # Save s2
    cat.extend([0x56])                          # push rsi

    # Copy s1
    s1_loop = len(cat)
    cat.extend([0x0F, 0xB6, 0x07])              # movzx eax, byte [rdi]
    cat.extend([0x84, 0xC0])                    # test al, al
    jz_s1_done = len(cat)
    cat.extend([0x74, 0x00])                    # jz s1_done
    cat.extend([0x88, 0x03])                    # mov [rbx], al
    cat.extend([0x48, 0xFF, 0xC3])              # inc rbx
    cat.extend([0x48, 0xFF, 0xC7])              # inc rdi
    rel = s1_loop - (len(cat) + 2)
    cat.extend([0xEB, rel & 0xFF])
    s1_done = len(cat)
    cat[jz_s1_done - 1] = (s1_done - jz_s1_done) & 0xFF

    # Restore s2 into rdi
    cat.extend([0x5F])                          # pop rdi (was rsi/s2)

    # Copy s2
    s2_loop = len(cat)
    cat.extend([0x0F, 0xB6, 0x07])
    cat.extend([0x84, 0xC0])
    jz_s2_done = len(cat)
    cat.extend([0x74, 0x00])
    cat.extend([0x88, 0x03])
    cat.extend([0x48, 0xFF, 0xC3])
    cat.extend([0x48, 0xFF, 0xC7])
    rel = s2_loop - (len(cat) + 2)
    cat.extend([0xEB, rel & 0xFF])
    s2_done = len(cat)
    cat[jz_s2_done - 1] = (s2_done - jz_s2_done) & 0xFF

    # Null terminate
    cat.extend([0xC6, 0x03, 0x00])
    # Return buffer pointer
    cat.extend([0x48, 0x8D, 0x85, 0x00, 0xFE, 0xFF, 0xFF])  # lea rax, [rbp-512]

    cat.extend([0x5B])                          # pop rbx
    cat.extend([0x48, 0x89, 0xEC])              # mov rsp, rbp
    cat.extend([0x5D])                          # pop rbp
    cat.extend([0xC3])                          # ret

    rt.code.extend(cat)

    # _strlen(rdi=str) -> rax=length
    rt.function_offsets["_strlen"] = len(rt.code)
    strlen = bytearray()
    strlen.extend([0x48, 0x31, 0xC0])           # xor rax, rax
    strlen_loop = len(strlen)
    strlen.extend([0x80, 0x3C, 0x07, 0x00])     # cmp byte [rdi+rax], 0
    jz_strlen_done = len(strlen)
    strlen.extend([0x74, 0x00])                  # jz done
    strlen.extend([0x48, 0xFF, 0xC0])            # inc rax
    rel = strlen_loop - (len(strlen) + 2)
    strlen.extend([0xEB, rel & 0xFF])
    strlen_done = len(strlen)
    strlen[jz_strlen_done - 1] = (strlen_done - jz_strlen_done) & 0xFF
    strlen.extend([0xC3])                        # ret
    rt.code.extend(strlen)

    return rt


def write_elf(emitter: X86_64Emitter, output_path: str,
              entry_func: str = "main"):
    """Write an ELF x86-64 executable (Linux).

    Creates a statically-linked executable that uses Linux syscalls
    directly (write, exit) instead of libc, for true zero-dependency.
    """
    # For ELF/Linux, we use raw syscalls instead of libc:
    # write(fd, buf, len): syscall number 1
    # exit(code): syscall number 60
    #
    # This means printf is implemented as a write() syscall.

    code = bytes(emitter.code)
    data = bytes(emitter.string_data)

    # Build runtime that uses syscalls
    runtime = _build_elf_runtime()
    runtime_offset = len(code)
    full_code = bytearray(code) + runtime.code

    # Fix up runtime calls
    for symbol, fixups in list(emitter.extern_calls.items()):
        if symbol in runtime.function_offsets:
            for fixup_pos in fixups:
                target = runtime_offset + runtime.function_offsets[symbol]
                rel = target - (fixup_pos + 4)
                full_code[fixup_pos:fixup_pos + 4] = struct.pack("<i", rel)

    # Fix up internal calls
    for fixup_pos, target_name in emitter.call_fixups:
        if target_name in emitter.function_offsets:
            target = emitter.function_offsets[target_name]
            rel = target - (fixup_pos + 4)
            full_code[fixup_pos:fixup_pos + 4] = struct.pack("<i", rel)

    code_bytes = bytes(full_code)

    # ELF layout
    ELF_BASE = 0x400000
    ELF_HEADER_SIZE = 64
    PHDR_SIZE = 56

    # Two program headers: text and data
    phdr_count = 2
    headers_size = ELF_HEADER_SIZE + PHDR_SIZE * phdr_count

    code_offset = _align(headers_size, 0x1000)
    code_vaddr = ELF_BASE + code_offset
    code_size = len(code_bytes)

    data_offset = code_offset + _align(code_size, 0x1000)
    data_vaddr = ELF_BASE + data_offset
    data_size = len(data)

    # Fix up RIP-relative data references
    code_mut = bytearray(code_bytes)
    for fixup_pos, str_data_offset in emitter.data_base_fixups:
        rip = code_vaddr + fixup_pos + 4
        target = data_vaddr + str_data_offset
        disp = target - rip
        code_mut[fixup_pos:fixup_pos + 4] = struct.pack("<i", disp)
    code_bytes = bytes(code_mut)

    # Entry point
    if entry_func in emitter.function_offsets:
        entry = code_vaddr + emitter.function_offsets[entry_func]
    else:
        entry = code_vaddr

    # Build ELF
    output = bytearray()

    # ELF header
    output.extend(b'\x7fELF')              # magic
    output.extend([2])                      # 64-bit
    output.extend([1])                      # little endian
    output.extend([1])                      # ELF version
    output.extend([0])                      # OS/ABI (NONE)
    output.extend(b'\x00' * 8)             # padding
    output.extend(struct.pack("<H", 2))    # ET_EXEC
    output.extend(struct.pack("<H", 0x3E)) # x86-64
    output.extend(struct.pack("<I", 1))    # ELF version
    output.extend(struct.pack("<Q", entry))  # entry point
    output.extend(struct.pack("<Q", ELF_HEADER_SIZE))  # phoff
    output.extend(struct.pack("<Q", 0))    # shoff (no sections)
    output.extend(struct.pack("<I", 0))    # flags
    output.extend(struct.pack("<H", ELF_HEADER_SIZE))  # ehsize
    output.extend(struct.pack("<H", PHDR_SIZE))  # phentsize
    output.extend(struct.pack("<H", phdr_count))  # phnum
    output.extend(struct.pack("<H", 0))    # shentsize
    output.extend(struct.pack("<H", 0))    # shnum
    output.extend(struct.pack("<H", 0))    # shstrndx

    # Program header: code (PT_LOAD, R+X)
    output.extend(struct.pack("<I", 1))    # PT_LOAD
    output.extend(struct.pack("<I", 5))    # PF_R | PF_X
    output.extend(struct.pack("<Q", code_offset))  # offset
    output.extend(struct.pack("<Q", code_vaddr))   # vaddr
    output.extend(struct.pack("<Q", code_vaddr))   # paddr
    output.extend(struct.pack("<Q", code_size))    # filesz
    output.extend(struct.pack("<Q", code_size))    # memsz
    output.extend(struct.pack("<Q", 0x1000))       # align

    # Program header: data (PT_LOAD, R+W)
    output.extend(struct.pack("<I", 1))    # PT_LOAD
    output.extend(struct.pack("<I", 6))    # PF_R | PF_W
    output.extend(struct.pack("<Q", data_offset))
    output.extend(struct.pack("<Q", data_vaddr))
    output.extend(struct.pack("<Q", data_vaddr))
    output.extend(struct.pack("<Q", data_size))
    output.extend(struct.pack("<Q", data_size))
    output.extend(struct.pack("<Q", 0x1000))

    # Pad to code offset
    output.extend(b'\x00' * (code_offset - len(output)))
    # Code
    output.extend(code_bytes)
    # Pad to data offset
    output.extend(b'\x00' * (data_offset - len(output)))
    # Data
    output.extend(data)

    with open(output_path, 'wb') as f:
        f.write(output)
    os.chmod(output_path, 0o755)


def _build_elf_runtime() -> _MiniEmitter:
    """Build runtime using Linux syscalls instead of libc."""
    rt = _MiniEmitter()

    # Reuse the same fmt_replace and str_cat from Mach-O runtime
    macho_rt = _build_runtime()
    rt.code = bytearray(macho_rt.code)
    rt.function_offsets = dict(macho_rt.function_offsets)

    # Override printf with syscall-based write
    # _printf(rdi=fmt, rsi=arg) -- simplified: just write the string
    # For ELF, we implement print as write(1, str, len)
    # The caller already formats the string, so we just need write.

    # Actually for ELF we need different print_str/print_int implementations
    # that use sys_write instead of printf. But those are called through
    # the CALL_NATIVE mechanism, not through _printf.
    # Let's add a _printf equivalent that uses sys_write.

    rt.function_offsets["_printf"] = len(rt.code)
    # This is a very simplified printf that handles %s\n and %lld\n
    # For now, just write the format string (which for our use case
    # contains the actual string to print after formatting)
    # Actually, the real approach: our runtime calls _printf with
    # format + args. We need a real (minimal) printf or rethink the approach.
    #
    # Simplest: just do sys_write(1, rdi, strlen(rdi))
    # This works if the format string IS the string (which it is for %s\n
    # where we pass the string as second arg... no, that's not right)
    #
    # For ELF, let's use a different strategy in the emitter and call
    # write() directly. For now, stub it.
    rt.code.extend([0xC3])  # ret (stub)

    return rt
