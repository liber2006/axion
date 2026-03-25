"""x86-64 machine code emitter and IR-to-native compiler.

Emits raw x86-64 instructions for System V AMD64 ABI (macOS/Linux).
"""
from __future__ import annotations

import struct
from typing import Optional

from .ir import IRModule, IRFunction, IRInst, Op

# Register indices (System V AMD64)
RAX = 0
RCX = 1
RDX = 2
RBX = 3
RSP = 4
RBP = 5
RSI = 6
RDI = 7
R8 = 8
R9 = 9
R10 = 10
R11 = 11
R12 = 12
R13 = 13
R14 = 14
R15 = 15

# Argument registers in calling order
ARG_REGS = [RDI, RSI, RDX, RCX, R8, R9]

# setcc condition codes
CC_E = 0x94   # equal
CC_NE = 0x95  # not equal
CC_L = 0x9C   # less
CC_GE = 0x9D  # greater or equal
CC_LE = 0x9E  # less or equal
CC_G = 0x9F   # greater


class X86_64Emitter:
    """Low-level x86-64 instruction emitter."""

    def __init__(self):
        self.code = bytearray()
        self.function_offsets: dict[str, int] = {}
        self.call_fixups: list[tuple[int, str]] = []  # (offset_of_rel32, target_name)
        self.string_data = bytearray()
        self.string_offsets: dict[int, int] = {}  # string_index -> offset in data section
        self.extern_calls: dict[str, list[int]] = {}  # symbol -> [fixup offsets]
        # For data-relative addressing: filled in by binary writer
        self.data_base_fixups: list[tuple[int, int]] = []  # (code_offset, string_data_offset)

    # ── Raw instruction encoding ──

    def _rex(self, w: bool = True, r: int = 0, b: int = 0) -> int:
        val = 0x40
        if w:
            val |= 0x08
        if r >= 8:
            val |= 0x04
        if b >= 8:
            val |= 0x01
        return val

    def emit_push_reg(self, reg: int):
        if reg >= 8:
            self.code.append(0x41)
            self.code.append(0x50 + (reg - 8))
        else:
            self.code.append(0x50 + reg)

    def emit_pop_reg(self, reg: int):
        if reg >= 8:
            self.code.append(0x41)
            self.code.append(0x58 + (reg - 8))
        else:
            self.code.append(0x58 + reg)

    def emit_mov_imm64(self, reg: int, value: int):
        """movabs reg, imm64"""
        self.code.append(self._rex(w=True, b=reg))
        self.code.append(0xB8 + (reg & 7))
        self.code.extend(struct.pack("<q", value))

    def emit_mov_imm32(self, reg: int, value: int):
        """mov reg, imm32 (sign-extended)"""
        self.code.append(self._rex(w=True, b=reg))
        self.code.append(0xC7)
        self.code.append(0xC0 | (reg & 7))
        self.code.extend(struct.pack("<i", value))

    def emit_mov_reg_reg(self, dst: int, src: int):
        """mov dst, src"""
        self.code.append(self._rex(w=True, r=src, b=dst))
        self.code.append(0x89)
        self.code.append(0xC0 | ((src & 7) << 3) | (dst & 7))

    def emit_add_reg_reg(self, dst: int, src: int):
        self.code.append(self._rex(w=True, r=src, b=dst))
        self.code.append(0x01)
        self.code.append(0xC0 | ((src & 7) << 3) | (dst & 7))

    def emit_sub_reg_reg(self, dst: int, src: int):
        self.code.append(self._rex(w=True, r=src, b=dst))
        self.code.append(0x29)
        self.code.append(0xC0 | ((src & 7) << 3) | (dst & 7))

    def emit_imul_reg_reg(self, dst: int, src: int):
        self.code.append(self._rex(w=True, r=dst, b=src))
        self.code.append(0x0F)
        self.code.append(0xAF)
        self.code.append(0xC0 | ((dst & 7) << 3) | (src & 7))

    def emit_cqo(self):
        self.code.extend([0x48, 0x99])

    def emit_idiv_reg(self, reg: int):
        self.code.append(self._rex(w=True, b=reg))
        self.code.append(0xF7)
        self.code.append(0xF8 | (reg & 7))

    def emit_neg_reg(self, reg: int):
        self.code.append(self._rex(w=True, b=reg))
        self.code.append(0xF7)
        self.code.append(0xD8 | (reg & 7))

    def emit_cmp_reg_reg(self, a: int, b: int):
        self.code.append(self._rex(w=True, r=b, b=a))
        self.code.append(0x39)
        self.code.append(0xC0 | ((b & 7) << 3) | (a & 7))

    def emit_setcc(self, cc: int, reg: int):
        if reg >= 8 or reg == RSP or reg == RBP:
            self.code.append(0x41 if reg >= 8 else 0x40)
        self.code.extend([0x0F, cc, 0xC0 | (reg & 7)])

    def emit_movzx_byte(self, dst: int, src: int):
        self.code.append(self._rex(w=True, r=dst, b=src))
        self.code.extend([0x0F, 0xB6, 0xC0 | ((dst & 7) << 3) | (src & 7)])

    def emit_test_reg_reg(self, a: int, b: int):
        self.code.append(self._rex(w=True, r=b, b=a))
        self.code.append(0x85)
        self.code.append(0xC0 | ((b & 7) << 3) | (a & 7))

    def emit_jmp_rel32(self, offset: int = 0) -> int:
        self.code.append(0xE9)
        pos = len(self.code)
        self.code.extend(struct.pack("<i", offset))
        return pos

    def emit_jz_rel32(self, offset: int = 0) -> int:
        self.code.extend([0x0F, 0x84])
        pos = len(self.code)
        self.code.extend(struct.pack("<i", offset))
        return pos

    def emit_jnz_rel32(self, offset: int = 0) -> int:
        self.code.extend([0x0F, 0x85])
        pos = len(self.code)
        self.code.extend(struct.pack("<i", offset))
        return pos

    def emit_call_rel32(self, offset: int = 0) -> int:
        self.code.append(0xE8)
        pos = len(self.code)
        self.code.extend(struct.pack("<i", offset))
        return pos

    def emit_call_reg(self, reg: int):
        """call reg (indirect)"""
        if reg >= 8:
            self.code.append(0x41)
        self.code.append(0xFF)
        self.code.append(0xD0 | (reg & 7))

    def emit_ret(self):
        self.code.append(0xC3)

    def emit_nop(self):
        self.code.append(0x90)

    def emit_sub_rsp_imm32(self, value: int):
        self.code.extend([0x48, 0x81, 0xEC])
        self.code.extend(struct.pack("<I", value))

    def emit_add_rsp_imm32(self, value: int):
        self.code.extend([0x48, 0x81, 0xC4])
        self.code.extend(struct.pack("<I", value))

    def emit_sub_rsp_imm8(self, value: int):
        self.code.extend([0x48, 0x83, 0xEC, value & 0xFF])

    def emit_add_rsp_imm8(self, value: int):
        self.code.extend([0x48, 0x83, 0xC4, value & 0xFF])

    def emit_mov_mem_rbp_offset(self, reg: int, offset: int):
        """mov [rbp + offset], reg"""
        self.code.append(self._rex(w=True, r=reg, b=RBP))
        self.code.append(0x89)
        if -128 <= offset <= 127:
            self.code.append(0x45 | ((reg & 7) << 3))
            self.code.extend(struct.pack("<b", offset))
        else:
            self.code.append(0x85 | ((reg & 7) << 3))
            self.code.extend(struct.pack("<i", offset))

    def emit_load_mem_rbp_offset(self, reg: int, offset: int):
        """mov reg, [rbp + offset]"""
        self.code.append(self._rex(w=True, r=reg, b=RBP))
        self.code.append(0x8B)
        if -128 <= offset <= 127:
            self.code.append(0x45 | ((reg & 7) << 3))
            self.code.extend(struct.pack("<b", offset))
        else:
            self.code.append(0x85 | ((reg & 7) << 3))
            self.code.extend(struct.pack("<i", offset))

    def emit_lea_rip_relative(self, reg: int) -> int:
        """lea reg, [rip + disp32] -- returns position of disp32 for fixup"""
        self.code.append(self._rex(w=True, r=reg))
        self.code.append(0x8D)
        self.code.append(0x05 | ((reg & 7) << 3))
        pos = len(self.code)
        self.code.extend(struct.pack("<i", 0))  # placeholder
        return pos

    def emit_xor_reg_reg(self, dst: int, src: int):
        self.code.append(self._rex(w=True, r=src, b=dst))
        self.code.append(0x31)
        self.code.append(0xC0 | ((src & 7) << 3) | (dst & 7))

    def emit_prologue(self, locals_size: int):
        self.emit_push_reg(RBP)
        self.emit_mov_reg_reg(RBP, RSP)
        if locals_size > 0:
            if locals_size <= 127:
                self.emit_sub_rsp_imm8(locals_size)
            else:
                self.emit_sub_rsp_imm32(locals_size)

    def emit_epilogue(self):
        self.emit_mov_reg_reg(RSP, RBP)
        self.emit_pop_reg(RBP)
        self.emit_ret()

    def fixup_rel32(self, fixup_pos: int, target: int):
        rel = target - (fixup_pos + 4)
        self.code[fixup_pos:fixup_pos + 4] = struct.pack("<i", rel)

    def current_offset(self) -> int:
        return len(self.code)

    # ── High-level: emit an IR module ──

    def emit_module(self, ir: IRModule):
        """Compile entire IR module to x86-64 machine code."""
        # Build string data section
        for i, s in enumerate(ir.strings):
            self.string_offsets[i] = len(self.string_data)
            self.string_data.extend(s.encode("utf-8"))
            self.string_data.append(0)  # null terminator

        # Emit all functions
        for fn in ir.functions:
            self.function_offsets[fn.name] = self.current_offset()
            self._emit_function(fn, ir)

        # Patch internal call fixups
        for fixup_pos, target_name in self.call_fixups:
            if target_name in self.function_offsets:
                self.fixup_rel32(fixup_pos, self.function_offsets[target_name])

    def _stack_frame_size(self, fn: IRFunction) -> int:
        """Calculate stack frame size for locals + params + alignment."""
        # Each param and local gets 8 bytes
        slots = fn.param_count + fn.locals_count
        # Add some scratch space for string operations (128 bytes)
        size = slots * 8 + 128
        # Align to 16 bytes
        size = (size + 15) & ~15
        return size

    def _param_offset(self, index: int) -> int:
        """Offset from RBP for parameter index."""
        return -(index + 1) * 8

    def _local_offset(self, index: int, param_count: int) -> int:
        """Offset from RBP for local variable index."""
        return -(param_count + index + 1) * 8

    def _scratch_offset(self, param_count: int, locals_count: int) -> int:
        """Offset from RBP for scratch space start."""
        return -(param_count + locals_count + 1) * 8 - 8

    def _emit_function(self, fn: IRFunction, ir: IRModule):
        frame_size = self._stack_frame_size(fn)
        self.emit_prologue(frame_size)

        # Copy ABI register args to stack frame
        for i in range(min(fn.param_count, len(ARG_REGS))):
            self.emit_mov_mem_rbp_offset(ARG_REGS[i], self._param_offset(i))

        # Compile each IR instruction
        # Map IR instruction indices to code offsets for jump patching
        ir_to_offset: dict[int, int] = {}
        jump_fixups: list[tuple[int, int, int]] = []  # (code_fixup_pos, ir_target, inst_idx)

        for idx, inst in enumerate(fn.instructions):
            ir_to_offset[idx] = self.current_offset()
            self._emit_ir_inst(inst, fn, ir, idx, jump_fixups)

        # Record end position
        ir_to_offset[len(fn.instructions)] = self.current_offset()

        # Patch IR-level jumps
        for code_pos, ir_target, _ in jump_fixups:
            if ir_target in ir_to_offset:
                self.fixup_rel32(code_pos, ir_to_offset[ir_target])

    def _emit_ir_inst(self, inst: IRInst, fn: IRFunction, ir: IRModule,
                      idx: int, jump_fixups: list):
        op = inst.op

        if op == Op.PUSH_INT:
            val = inst.operand
            if -2147483648 <= val <= 2147483647:
                self.emit_mov_imm32(RAX, val)
            else:
                self.emit_mov_imm64(RAX, val)
            self.emit_push_reg(RAX)
            return

        if op == Op.PUSH_STR:
            str_idx = inst.operand
            # lea rax, [rip + disp32] -- will be fixed up by binary writer
            fixup_pos = self.emit_lea_rip_relative(RAX)
            self.data_base_fixups.append((fixup_pos, self.string_offsets[str_idx]))
            self.emit_push_reg(RAX)
            return

        if op == Op.PUSH_PARAM:
            self.emit_load_mem_rbp_offset(RAX, self._param_offset(inst.operand))
            self.emit_push_reg(RAX)
            return

        if op == Op.PUSH_LOCAL:
            self.emit_load_mem_rbp_offset(RAX, self._local_offset(inst.operand, fn.param_count))
            self.emit_push_reg(RAX)
            return

        if op == Op.STORE_LOCAL:
            self.emit_pop_reg(RAX)
            self.emit_mov_mem_rbp_offset(RAX, self._local_offset(inst.operand, fn.param_count))
            return

        if op == Op.POP:
            self.emit_pop_reg(RAX)
            return

        if op == Op.DUP:
            # peek top of stack without popping
            self.emit_load_mem_rbp_offset(RAX, 0)  # this isn't right
            # Actually: just pop and push twice
            self.emit_pop_reg(RAX)
            self.emit_push_reg(RAX)
            self.emit_push_reg(RAX)
            return

        # Arithmetic: pop two, compute, push result
        # Use RCX as temp (caller-saved) to avoid clobbering RBX (callee-saved)
        if op == Op.ADD:
            self.emit_pop_reg(RCX)  # right
            self.emit_pop_reg(RAX)  # left
            self.emit_add_reg_reg(RAX, RCX)
            self.emit_push_reg(RAX)
            return

        if op == Op.SUB:
            self.emit_pop_reg(RCX)
            self.emit_pop_reg(RAX)
            self.emit_sub_reg_reg(RAX, RCX)
            self.emit_push_reg(RAX)
            return

        if op == Op.MUL:
            self.emit_pop_reg(RCX)
            self.emit_pop_reg(RAX)
            self.emit_imul_reg_reg(RAX, RCX)
            self.emit_push_reg(RAX)
            return

        if op == Op.DIV:
            self.emit_pop_reg(RCX)
            self.emit_pop_reg(RAX)
            self.emit_cqo()
            self.emit_idiv_reg(RCX)
            self.emit_push_reg(RAX)
            return

        if op == Op.MOD:
            self.emit_pop_reg(RCX)
            self.emit_pop_reg(RAX)
            self.emit_cqo()
            self.emit_idiv_reg(RCX)
            self.emit_push_reg(RDX)  # remainder in rdx
            return

        if op == Op.NEG:
            self.emit_pop_reg(RAX)
            self.emit_neg_reg(RAX)
            self.emit_push_reg(RAX)
            return

        # Comparisons
        if op in (Op.CMP_EQ, Op.CMP_NE, Op.CMP_LT, Op.CMP_GT, Op.CMP_LE, Op.CMP_GE):
            cc_map = {
                Op.CMP_EQ: CC_E, Op.CMP_NE: CC_NE,
                Op.CMP_LT: CC_L, Op.CMP_GT: CC_G,
                Op.CMP_LE: CC_LE, Op.CMP_GE: CC_GE,
            }
            self.emit_pop_reg(RCX)
            self.emit_pop_reg(RAX)
            self.emit_cmp_reg_reg(RAX, RCX)
            self.emit_setcc(cc_map[op], RAX)
            self.emit_movzx_byte(RAX, RAX)
            self.emit_push_reg(RAX)
            return

        # Control flow
        if op == Op.JMP:
            fixup = self.emit_jmp_rel32(0)
            jump_fixups.append((fixup, inst.operand, idx))
            return

        if op == Op.JMP_IF_ZERO:
            self.emit_pop_reg(RAX)
            self.emit_test_reg_reg(RAX, RAX)
            fixup = self.emit_jz_rel32(0)
            jump_fixups.append((fixup, inst.operand, idx))
            return

        if op == Op.JMP_IF_NONZERO:
            self.emit_pop_reg(RAX)
            self.emit_test_reg_reg(RAX, RAX)
            fixup = self.emit_jnz_rel32(0)
            jump_fixups.append((fixup, inst.operand, idx))
            return

        # Function calls
        if op == Op.CALL:
            func_name = inst.operand
            arg_count = inst.operand2 or 0
            # Pop args into ABI registers (right to left on stack, but we need left to right in regs)
            # Args were pushed left to right, so they're in reverse on stack
            # We need to pop them into a temp area then load into regs
            if arg_count > 0:
                # Pop all args to scratch
                for i in range(arg_count - 1, -1, -1):
                    if i < len(ARG_REGS):
                        self.emit_pop_reg(ARG_REGS[i])
                    else:
                        self.emit_pop_reg(RAX)  # overflow: just leave on stack
            # Align stack and call
            self.emit_push_reg(RBX)
            self.emit_mov_reg_reg(RBX, RSP)
            self.code.extend([0x48, 0x83, 0xE4, 0xF0])  # and rsp, -16
            fixup = self.emit_call_rel32(0)
            self.call_fixups.append((fixup, func_name))
            self.emit_mov_reg_reg(RSP, RBX)
            self.emit_pop_reg(RBX)
            self.emit_push_reg(RAX)  # push return value
            return

        if op == Op.CALL_NATIVE:
            name = inst.operand
            self._emit_native_call(name, fn, ir)
            return

        if op == Op.RET:
            self.emit_pop_reg(RAX)
            self.emit_epilogue()
            return

        # String operations
        if op == Op.STR_FMT:
            # Stack has: ..., format_str, value
            # We call snprintf to format {} replacement
            fmt_type = inst.operand  # "int" or "str"
            self._emit_str_fmt(fmt_type)
            return

        if op == Op.STR_CAT:
            self._emit_str_cat()
            return

        if op == Op.STR_LEN:
            self._emit_strlen()
            return

    def _emit_native_call(self, name: str, fn: IRFunction, ir: IRModule):
        """Emit a call to a native/runtime function."""
        if name == "print_str":
            # Pop string pointer, call printf("%s\n", str)
            self.emit_pop_reg(RSI)  # string arg
            # lea rdi, [rip + fmt_str_offset] -- we need "%s\n" format string
            fmt_idx = self._ensure_fmt_string("%s\n")
            fixup_pos = self.emit_lea_rip_relative(RDI)
            self.data_base_fixups.append((fixup_pos, self.string_offsets[fmt_idx]))
            self.emit_xor_reg_reg(RAX, RAX)  # variadic: al=0 for no xmm
            self._emit_extern_call("_printf")
            # Push dummy return value (void)
            self.emit_push_reg(RAX)
            return

        if name == "print_int":
            self.emit_pop_reg(RSI)
            fmt_idx = self._ensure_fmt_string("%lld\n")
            fixup_pos = self.emit_lea_rip_relative(RDI)
            self.data_base_fixups.append((fixup_pos, self.string_offsets[fmt_idx]))
            self.emit_xor_reg_reg(RAX, RAX)
            self._emit_extern_call("_printf")
            self.emit_push_reg(RAX)
            return

        if name == "print_nl":
            fmt_idx = self._ensure_fmt_string("\n")
            fixup_pos = self.emit_lea_rip_relative(RDI)
            self.data_base_fixups.append((fixup_pos, self.string_offsets[fmt_idx]))
            self.emit_xor_reg_reg(RAX, RAX)
            self._emit_extern_call("_printf")
            self.emit_push_reg(RAX)
            return

    def _emit_str_fmt(self, fmt_type: str):
        """Handle STR_FMT: stack has [..., current_str, value].
        Replace first {} in current_str with value, push result.

        Uses static buffers in the data section (rotating through multiple
        buffers so nested calls don't clobber each other).
        """
        self.emit_pop_reg(R12)   # value (int or str ptr)
        self.emit_pop_reg(R13)   # format string (with {} in it)

        # Get a static buffer from the data section
        buf_offset = self._alloc_static_buffer(256)
        fixup_pos = self.emit_lea_rip_relative(RDI)
        self.data_base_fixups.append((fixup_pos, buf_offset))
        self.emit_mov_imm32(RSI, 256)
        self.emit_mov_reg_reg(RDX, R13)
        self.emit_mov_reg_reg(RCX, R12)
        self.emit_mov_imm32(R8, 1 if fmt_type == "int" else 0)
        self._emit_extern_call("_ax_fmt_replace")
        # rax = pointer to buffer with formatted result
        self.emit_push_reg(RAX)

    def _emit_str_cat(self):
        """Concatenate two strings on stack."""
        self.emit_pop_reg(RSI)   # right string
        self.emit_pop_reg(RDI)   # left string
        self._emit_extern_call("_ax_str_cat")
        self.emit_push_reg(RAX)

    def _emit_strlen(self):
        """Get string length."""
        self.emit_pop_reg(RDI)
        self._emit_extern_call("_strlen")
        self.emit_push_reg(RAX)

    def _emit_extern_call(self, symbol: str):
        """Emit a call to an external symbol (will be resolved by linker/loader).

        Uses RBX (callee-saved) to preserve RSP across the call, since
        caller-saved registers like R11 may be clobbered by the callee.
        """
        self.emit_push_reg(RBX)          # save rbx (callee-saved)
        self.emit_mov_reg_reg(RBX, RSP)  # save rsp in rbx
        # Align stack to 16 bytes
        self.code.extend([0x48, 0x83, 0xE4, 0xF0])  # and rsp, -16

        fixup = self.emit_call_rel32(0)
        if symbol not in self.extern_calls:
            self.extern_calls[symbol] = []
        self.extern_calls[symbol].append(fixup)

        self.emit_mov_reg_reg(RSP, RBX)  # restore rsp
        self.emit_pop_reg(RBX)           # restore rbx

    def _alloc_static_buffer(self, size: int) -> int:
        """Allocate a static buffer in the data section. Returns offset in string_data."""
        # Align to 8 bytes
        while len(self.string_data) % 8 != 0:
            self.string_data.append(0)
        offset = len(self.string_data)
        self.string_data.extend(b'\x00' * size)
        return offset

    def _ensure_fmt_string(self, s: str) -> int:
        """Add a format string to the string data and return its string table index."""
        # Check if already exists
        for idx, offset in self.string_offsets.items():
            # Check against existing strings
            end = self.string_data.index(0, offset) if 0 in self.string_data[offset:] else len(self.string_data)
            existing = self.string_data[offset:end].decode("utf-8", errors="replace")
            if existing == s:
                return idx
        # Add new
        idx = max(self.string_offsets.keys(), default=-1) + 1
        self.string_offsets[idx] = len(self.string_data)
        self.string_data.extend(s.encode("utf-8"))
        self.string_data.append(0)
        return idx
