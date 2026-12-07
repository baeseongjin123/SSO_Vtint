#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
BitCover  (논문의 BitCover 를 ELF/x86-64 에 대응)

역할: ELFParser 가 준 후보 vtable 을 바탕으로 바이너리를 디스어셈블(capstone)하여
  (1) 가상 호출 지점(virtual call site) 을 찾고,
  (2) 각 호출 직전의 'vtable base 포인터가 살아있는' 계측 윈도우를 확정하며,
  (3) 코드 안의 vtable 주소 참조(생성자의 vfptr 대입) 를 찾아 후보를 '진짜 vtable' 로 확정한다.

가상 호출 코드 패턴 (g++ -O0, Itanium ABI):
    mov rBASE, [rTHIS]        ; 객체에서 vfptr 로드  → rBASE = vtable base   (base load)
    mov rSLOT, [rBASE + k*8]  ; 슬롯에서 함수포인터 로드                       (slot load)
    ...
    call rSLOT               ; 간접 호출 = 가상 디스패치

계측 윈도우 = [base load .. slot load] (연속). 이 구간을 트램펄린으로 detour 하면
base load 직후 rBASE(=vtable) 로 검사 루틴을 호출할 수 있다.
"""
import sys, json, struct
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_REG as CS_OP_REG, X86_OP_MEM as CS_OP_MEM, X86_OP_IMM as CS_OP_IMM
from capstone.x86 import X86_REG_RIP, X86_REG_RSP
from elfparser import ELFParser, _hex


class BitCover:
    def __init__(self, parser: ELFParser, parse_result: dict):
        self.p = parser
        self.pr = parse_result
        self.md = Cs(CS_ARCH_X86, CS_MODE_64)
        self.md.detail = True
        # [13주차 R4] 그룹 안의 모든 주소점(1·2·3차 vptr 값)을 참조 대상으로 본다
        self.vtable_addr_points = {}
        for v in parse_result["candidate_vtables"]:
            for ap in v.get("addr_points", [v["addr_point"]]):
                self.vtable_addr_points[ap] = v

    def data_refs(self):
        """[13주차 R1·R8] 데이터 섹션 안의 vtable 주소점 참조 (8바이트 정렬 값).

        코드 immediate 만 패치하면 다음을 놓친다.
          - 전역 객체를 상수 초기화해서 .data 에 vptr 이 미리 기록된 경우 (R8, N_static)
          - VTT(_ZTT*) 안의 vtable·construction vtable 주소 (R1, 가상 상속)
        원논문은 relocation 표로 이런 참조를 찾는다. -no-pie ELF 에는 relocation 이 남지 않으므로
        '값이 확정 후보 vtable 의 주소점과 정확히 같은 8바이트 정렬 칸' 을 참조로 본다.
        """
        out = []
        groups = [(v["vaddr"], v["vaddr"] + v["size"]) for v in self.pr["candidate_vtables"]]
        for (name, addr, size, flags, data) in self.p.sections:
            SHF_ALLOC, SHF_EXEC = 0x2, 0x4
            if not (flags & SHF_ALLOC) or (flags & SHF_EXEC):
                continue
            if not (name.startswith(".rodata") or name.startswith(".data")):
                continue
            start = (-addr) % 8
            for off in range(start, len(data) - 7, 8):
                val = struct.unpack_from("<Q", data, off)[0]
                if val not in self.vtable_addr_points:
                    continue
                va = addr + off
                if any(s <= va < e for (s, e) in groups):
                    continue    # vtable 그룹 내부(복사되는 쪽)는 제외
                vt = self.vtable_addr_points[val]
                out.append({
                    "vaddr": va,
                    "section": name,
                    "value": val,
                    "symbol": self.p.symbols.get(va, ""),
                    "target_vtable": vt["name"],
                    "target_addr_point": val,
                })
        return out

    def _exec_sections(self):
        out = []
        for (name, addr, size, flags, data) in self.p.sections:
            if flags & 0x4:  # SHF_EXECINSTR
                out.append((name, addr, data))
        return out

    def analyze(self):
        vcall_sites = []
        vref_sites = []
        unsupported = []   # [13주차 R12] 우리가 계측하지 못하는 간접 호출 형태
        for (name, base, data) in self._exec_sections():
            insns = list(self.md.disasm(data, base))
            # 직접 분기 목적지 (계측 윈도우 중간으로 들어오는 분기가 있으면 detour 하면 안 됨)
            self.branch_targets = set()
            for ins in insns:
                if ins.group(1) or ins.group(2):   # CS_GRP_JUMP, CS_GRP_CALL
                    if len(ins.operands) == 1 and ins.operands[0].type == CS_OP_IMM:
                        self.branch_targets.add(ins.operands[0].imm)
            # 주소 → 인덱스
            for idx, ins in enumerate(insns):
                # ---- (3) vtable 주소 참조 (immediate) ----
                for op in ins.operands:
                    if op.type == CS_OP_IMM and op.imm in self.vtable_addr_points:
                        vt = self.vtable_addr_points[op.imm]
                        vref_sites.append({
                            "vaddr": ins.address,
                            "text": "%s %s" % (ins.mnemonic, ins.op_str),
                            "insn_bytes": ins.bytes.hex(),
                            "imm": op.imm,
                            "imm_size": op.size if op.size in (4, 8) else 4,
                            "target_vtable": vt["name"],
                            "target_addr_point": op.imm,
                        })
                # ---- (1)(2) 가상 호출 지점 ----
                if ins.mnemonic == "call" and len(ins.operands) == 1 and \
                        ins.operands[0].type == CS_OP_REG:
                    site = self._match_vcall(insns, idx)
                    if site:
                        vcall_sites.append(site)
                # [13주차 R12] call qword ptr [reg+disp] (-O1/-O2 의 가상 호출 형태) 는 아직 계측 못 함.
                #   RIP 상대(PLT/GOT 호출)와 rsp 기준은 가상 호출이 아니므로 제외.
                elif ins.mnemonic == "call" and len(ins.operands) == 1 and \
                        ins.operands[0].type == CS_OP_MEM:
                    m = ins.operands[0].mem
                    if m.base not in (0, X86_REG_RIP, X86_REG_RSP):
                        unsupported.append({"vaddr": ins.address,
                                            "text": "%s %s" % (ins.mnemonic, ins.op_str)})
        return {"vcall_sites": vcall_sites, "vref_sites": vref_sites,
                "unsupported_calls": unsupported}

    # [13주차 R7] slot load ~ call 사이 허용 명령 수. 인자 5개 호출은 사이에 인자 계산이 26개 들어간다.
    BACKTRACK = 64

    def _match_vcall(self, insns, call_idx):
        """call rSLOT 에서 역추적하여 base load / slot load 윈도우 확정.

        인식하는 g++ -O0 형태:
            mov rB, [rT(+d)]      ; base load  (rB = vptr)
            [add rB, imm]         ; [13주차 R6] slot k>=1 은 오프셋을 따로 더한다 (k*8)
            mov rS, [rB(+d)]      ; slot load
            ... (rS 를 건드리지 않는 명령 최대 BACKTRACK 개)
            call rS
        """
        call = insns[call_idx]
        slot_reg = call.operands[0].reg
        # 역방향으로 slot_reg 를 메모리 로드로 정의하는 slot load 찾기
        for k in range(call_idx - 1, max(-1, call_idx - self.BACKTRACK), -1):
            ins = insns[k]
            if ins.mnemonic != "mov" or len(ins.operands) != 2:
                # slot_reg 가 다른 방식으로 재정의되면 중단
                if self._writes_reg(ins, slot_reg):
                    return None
                continue
            dst, src = ins.operands
            if dst.type == CS_OP_REG and dst.reg == slot_reg and src.type == CS_OP_MEM:
                # slot load 발견. 메모리 base 레지스터 = vtable base.
                base_reg = src.mem.base
                if base_reg in (0, X86_REG_RIP) or src.mem.index != 0:
                    return None
                slot_load = ins
                # [13주차 R6] slot load 바로 앞의 'add base_reg, imm' 은 slot 쪽에 포함
                j = k - 1
                add_ins = None
                if j >= 0 and insns[j].mnemonic == "add" and len(insns[j].operands) == 2:
                    a0, a1 = insns[j].operands
                    if a0.type == CS_OP_REG and a0.reg == base_reg and a1.type == CS_OP_IMM:
                        add_ins = insns[j]
                        j -= 1
                # 그 앞 명령이 base load (mov base_reg, [reg]) 인지 확인
                if j < 0:
                    return None
                prev = insns[j]
                if prev.mnemonic == "mov" and len(prev.operands) == 2:
                    pdst, psrc = prev.operands
                    if pdst.type == CS_OP_REG and pdst.reg == base_reg and psrc.type == CS_OP_MEM \
                            and psrc.mem.base not in (0, X86_REG_RIP):
                        base_load = prev
                        win_start = base_load.address
                        win_end = slot_load.address + slot_load.size
                        win_len = win_end - win_start
                        if win_len < 5:
                            return None
                        # 윈도우 중간으로 들어오는 분기가 있으면 detour 불가
                        if any(win_start < t < win_end for t in self.branch_targets):
                            return None
                        slot_part = (bytes(add_ins.bytes) if add_ins else b"") + bytes(slot_load.bytes)
                        win_bytes = bytes(base_load.bytes) + slot_part
                        return {
                            "call_vaddr": call.address,
                            "call_text": "%s %s" % (call.mnemonic, call.op_str),
                            "base_reg": base_load.reg_name(base_reg),
                            "slot_reg": call.reg_name(slot_reg),
                            "window_vaddr": win_start,
                            "window_len": win_len,
                            "window_bytes": win_bytes.hex(),
                            "base_load_bytes": bytes(base_load.bytes).hex(),
                            "slot_load_bytes": slot_part.hex(),   # [add +] slot load
                            "resume_vaddr": win_end,
                            "base_load": "%s %s" % (base_load.mnemonic, base_load.op_str),
                            "slot_load": ("%s %s; " % (add_ins.mnemonic, add_ins.op_str) if add_ins else "")
                                         + "%s %s" % (slot_load.mnemonic, slot_load.op_str),
                            "gap_insns": call_idx - k - 1,
                        }
            if dst.type == CS_OP_REG and dst.reg == slot_reg:
                return None  # slot_reg 가 메모리 로드가 아닌 다른 것으로 정의됨
        return None

    @staticmethod
    def _writes_reg(ins, reg):
        try:
            _, regs_write = ins.regs_access()
            return reg in regs_write
        except Exception:
            return False


def run(path):
    p = ELFParser(path)
    pr = p.result()
    bc = BitCover(p, pr)
    cov = bc.analyze()
    drefs = bc.data_refs()
    # 참조(코드 immediate 또는 데이터 칸)가 있는 vtable 그룹을 '확정' 으로 표기
    referenced = {v["target_addr_point"] for v in cov["vref_sites"]} | \
                 {d["target_addr_point"] for d in drefs}
    confirmed = []
    for v in pr["candidate_vtables"]:
        v = dict(v)
        v["confirmed"] = any(ap in referenced for ap in v.get("addr_points", [v["addr_point"]]))
        confirmed.append(v)
    return {
        "path": path,
        "vtables": confirmed,
        "vcall_sites": cov["vcall_sites"],
        "vref_sites": cov["vref_sites"],
        "data_ref_sites": drefs,
        "unsupported_calls": cov["unsupported_calls"],
        "pie": pr["pie"],
    }


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: bitcover.py <elf>", file=sys.stderr); sys.exit(2)
    r = run(sys.argv[1])
    print(json.dumps(_hex(r), indent=2, ensure_ascii=False))
    print("\n[BitCover] 확정 vtable %d, 가상호출 %d, vtable 참조 코드 %d / 데이터 %d, 미지원 호출 %d" % (
        sum(1 for v in r["vtables"] if v["confirmed"]),
        len(r["vcall_sites"]), len(r["vref_sites"]), len(r["data_ref_sites"]),
        len(r["unsupported_calls"])), file=sys.stderr)
