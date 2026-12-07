#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
VRewriter  (논문의 VRewriter 를 ELF 에 대응)

역할: BitCover 결과를 받아 원본 ELF 를 '실제로 재작성' 하여 보호 바이너리를 만든다.
  1. 읽기 전용 새 세그먼트 vtsec(0x500000) 생성
       - 페이지 선두 8바이트에 랜덤 ID 기록
       - 확정된 vtable 들을 그대로 복사(이전)
  2. 검사 코드 세그먼트(0x600000, R+X) 생성
       - freestanding 검사 루틴(vtint_check.c)을 ID 박아 컴파일·주입
       - 가상 호출마다 트램펄린 생성
  3. 코드 패치
       - 생성자의 vtable 참조(immediate)를 vtsec 의 새 주소점으로 교체
       - 가상 호출 계측 윈도우를 트램펄린으로 detour(jmp rel32)

트램펄린(가상 호출 직전):
     <base load>            ; rBASE = vtable base
     push rBASE; push rBASE ; 저장 + 16바이트 정렬
     mov rdi, rBASE         ; 인자 = vtable base
     movabs rax, &__vtint_check
     call rax               ; 검사(READONLY, ID). 실패 시 내부에서 종료코드 99
     pop rBASE; pop rBASE   ; 복원
     <slot load>            ; rSLOT = vtable[k]
     jmp resume             ; 원래 호출 지점으로 복귀
"""
import sys, os, json, struct, random, subprocess, tempfile
import lief
from elfparser import ELFParser, _hex
from bitcover import run as bitcover_run

VTSEC_VA = 0x500000      # 이전된 vtable + 페이지 ID (읽기 전용)
CODE_VA  = 0x600000      # 검사 루틴 + 트램펄린 (읽기+실행)

REG = {"rax":0,"rcx":1,"rdx":2,"rbx":3,"rsp":4,"rbp":5,"rsi":6,"rdi":7,
       "r8":8,"r9":9,"r10":10,"r11":11,"r12":12,"r13":13,"r14":14,"r15":15}


# ---- 최소 x86-64 인코더 ------------------------------------------------------
def _push(i):
    return bytes([0x50 + i]) if i < 8 else bytes([0x41, 0x50 + (i - 8)])

def _pop(i):
    return bytes([0x58 + i]) if i < 8 else bytes([0x41, 0x58 + (i - 8)])

def _mov_rdi_from(i):
    # mov rdi, reg_i   (89 /r : reg=src, r/m=rdi=7)
    rex = 0x48 | (0x04 if i >= 8 else 0)   # REX.W + REX.R(src 확장 시)
    modrm = 0xC0 | ((i & 7) << 3) | 7
    return bytes([rex, 0x89, modrm])

def _movabs_rax(imm):
    return b"\x48\xb8" + struct.pack("<Q", imm)

CALL_RAX = b"\xff\xd0"


def build_check_blob(idval, runtime_dir, vtsec_range=None):
    """vtint_check.c 를 ID 박아 컴파일→링크→objcopy. (blob bytes, entry_va) 반환.

    vtsec_range=(start, end) 를 주면 검사 루틴의 빠른 경로(13주차 R10)가 켜진다."""
    with tempfile.TemporaryDirectory() as td:
        obj = os.path.join(td, "check.o")
        elf = os.path.join(td, "check.elf")
        binf = os.path.join(td, "check.bin")
        src = os.path.join(runtime_dir, "vtint_check.c")
        ld  = os.path.join(runtime_dir, "check.ld")
        rng = []
        if vtsec_range:
            rng = ["-DVTSEC_START=0x%xUL" % vtsec_range[0], "-DVTSEC_END=0x%xUL" % vtsec_range[1]]
        if os.environ.get("VTINT_FAILSAFE", "1") == "0":   # 비교 실험용(13주차 R11 수정 전·후)
            rng.append("-DVTINT_NO_FAILSAFE")
        subprocess.check_call([
            "gcc", "-DVTINT_ID=0x%016xUL" % idval, *rng,
            "-ffreestanding", "-fno-pic", "-fno-pie", "-fno-stack-protector",
            "-fcf-protection=none", "-fno-asynchronous-unwind-tables",
            "-fno-builtin", "-fno-tree-loop-distribute-patterns",
            "-nostdlib", "-Os", "-c", src, "-o", obj])
        subprocess.check_call(["ld", "-T", ld, "-o", elf, obj])
        subprocess.check_call(["objcopy", "-O", "binary", elf, binf])
        blob = open(binf, "rb").read()
        # __vtint_check 심볼 VA
        from elftools.elf.elffile import ELFFile
        entry = None
        with open(elf, "rb") as fh:
            ef = ELFFile(fh)
            st = ef.get_section_by_name(".symtab")
            for s in st.iter_symbols():
                if s.name == "__vtint_check":
                    entry = s["st_value"]
        assert entry is not None, "entry symbol not found"
        return blob, entry


LEA_RSP_SUB128 = b"\x48\x8d\x64\x24\x80"              # lea rsp, [rsp-128]  (red zone 보호, 플래그 불변)
LEA_RSP_ADD128 = b"\x48\x8d\xa4\x24\x80\x00\x00\x00"  # lea rsp, [rsp+128]
PUSHFQ, POPFQ = b"\x9c", b"\x9d"
PUSH_RBP, POP_RBP = b"\x55", b"\x5d"
MOV_RBP_RSP = b"\x48\x89\xe5"
MOV_RSP_RBP = b"\x48\x89\xec"
AND_RSP_M16 = b"\x48\x83\xe4\xf0"                     # and rsp, -16
# System V 호출 규약에서 호출된 함수가 덮어써도 되는(caller-saved) 레지스터
CALLER_SAVED = ["rax", "rcx", "rdx", "rsi", "rdi", "r8", "r9", "r10", "r11"]


def build_trampoline(base_reg, base_bytes, slot_bytes, check_va, resume_va, tramp_va):
    """[13주차 R3] 검사 호출 전후로 caller-saved 레지스터 9개 + 플래그를 모두 보존한다.

    12주차 트램펄린은 base 레지스터만 저장했다. 그런데 `movabs rax,&check; call rax` 와 C 함수
    __vtint_check 는 rax·rcx·rdx·rsi·rdi·r8~r11 을 덮어쓴다. slot 0 + base=rax 인 예제에서는
    우연히 문제가 없었지만, `delete p`(base=rdx, rax=this) 처럼 윈도우 밖에서 계산해 둔 레지스터를
    호출 뒤에 다시 쓰는 지점에서는 this 가 망가져 크래시한다.
    스택 정렬은 rbp 에 원래 rsp 를 두고 `and rsp,-16` 으로 맞춘다(호출 지점의 정렬 상태와 무관).
    """
    i = REG[base_reg]
    t = bytearray()
    t += base_bytes                 # rBASE = [..]   (원래 base load)
    t += LEA_RSP_SUB128             # red zone 건너뜀
    t += PUSHFQ                     # 플래그 보존
    for r in CALLER_SAVED:
        t += _push(REG[r])
    t += PUSH_RBP
    t += _mov_rdi_from(i)           # rdi = base  (rbp 를 바꾸기 전에)
    t += MOV_RBP_RSP
    t += AND_RSP_M16                # 16바이트 정렬
    t += _movabs_rax(check_va)      # movabs rax, &check
    t += CALL_RAX                   # call rax   (탐지 시 내부에서 exit(99))
    t += MOV_RSP_RBP
    t += POP_RBP
    for r in reversed(CALLER_SAVED):
        t += _pop(REG[r])
    t += POPFQ
    t += LEA_RSP_ADD128
    t += slot_bytes                 # [add rBASE, k*8;] rSLOT = [base+disp]
    jmp_from = tramp_va + len(t)
    rel = resume_va - (jmp_from + 5)
    t += b"\xe9" + struct.pack("<i", rel)   # jmp resume
    return bytes(t)


def _seg(va, content, execflag):
    s = lief.ELF.Segment()
    s.type = lief.ELF.Segment.TYPE.LOAD
    f = lief.ELF.Segment.FLAGS.R
    if execflag:
        f = f | lief.ELF.Segment.FLAGS.X
    s.flags = f
    s.alignment = 0x1000
    s.virtual_address = va
    s.physical_address = va
    s.content = list(content)
    return s


class UnsupportedInput(Exception):
    """[13주차 R12] 보호할 수 없는 입력. 깨진 바이너리를 '성공'으로 내보내지 않고 거부한다."""


def check_supported(p, cov, allow_partial=False):
    """지원 범위(x86-64, -no-pie, g++ -O0 가상 호출 패턴) 밖이면 UnsupportedInput."""
    if p.is_pie:
        raise UnsupportedInput(
            "PIE(ET_DYN) 입력은 지원하지 않음: vtable 주소가 실행 시 재배치되어 "
            "immediate 패치·고정 VA vtsec 이 성립하지 않는다. -no-pie -fno-pie 로 다시 빌드할 것")
    uns = cov.get("unsupported_calls", [])
    if uns and not allow_partial:
        ex = ", ".join("0x%x %s" % (u["vaddr"], u["text"]) for u in uns[:3])
        raise UnsupportedInput(
            "계측할 수 없는 메모리 간접 호출 %d개 (예: %s). -O1 이상 최적화 빌드로 보임 → "
            "보호가 불완전하므로 거부 (-O0 로 다시 빌드하거나 --allow-partial)" % (len(uns), ex))
    confirmed = [v for v in cov["vtables"] if v.get("confirmed")]
    if confirmed and not cov["vcall_sites"] and not allow_partial:
        raise UnsupportedInput(
            "확정 vtable %d개가 있는데 계측 가능한 가상 호출이 0개 → 보호 효과 없음, 거부" % len(confirmed))


class VRewriter:
    def __init__(self, in_path, cov, runtime_dir, allow_partial=False):
        self.in_path = in_path
        self.cov = cov
        self.runtime_dir = runtime_dir
        self.p = ELFParser(in_path)
        self.log = []
        check_supported(self.p, cov, allow_partial)

    def _orig_bytes(self, vaddr, size):
        for (name, a, sz, flags, data) in self.p.sections:
            if a <= vaddr < a + sz:
                off = vaddr - a
                return data[off:off + size]
        raise ValueError("vaddr 0x%x not in any section" % vaddr)

    def rewrite(self, out_path, fixed_id=None):
        idval = fixed_id if fixed_id is not None else random.getrandbits(64)

        # ---- 1. vtsec (읽기전용): 페이지마다 ID + 이전된 vtable 그룹 ----
        # [13주차 R5] 검사는 vfptr 이 속한 4KB 페이지 선두 8바이트를 ID 로 본다.
        #   12주차는 ID 를 vtsec 맨 앞에 한 번만 써서, vtsec 이 4KB 를 넘으면 둘째 페이지부터 오탐.
        #   원논문처럼 페이지마다 선두에 ID 를 쓰고, 그룹이 페이지 경계에 걸치지 않게 다음 페이지로 민다.
        PAGE = 0x1000
        vtsec = bytearray()
        vtsec += struct.pack("<Q", idval)                 # 첫 페이지 선두 ID
        newpoint = {}                                     # old addr_point -> new addr_point
        moved = []
        for v in self.cov["vtables"]:
            if not v.get("confirmed"):
                continue
            size = v["size"]
            off = len(vtsec)
            if off // PAGE != (off + size - 1) // PAGE:   # 이 그룹이 페이지 경계를 넘는다
                if size > PAGE - 8:
                    self.log.append("[warn] %s 크기 %dB > 페이지-8 → 2쪽 이후 주소점은 ID 검사 실패 가능"
                                    % (v["name"], size))
                vtsec += b"\x00" * ((-len(vtsec)) % PAGE)  # 다음 페이지로 패딩
                vtsec += struct.pack("<Q", idval)          # 그 페이지 선두 ID
                off = len(vtsec)
            new_vaddr = VTSEC_VA + off
            vtsec += self._orig_bytes(v["vaddr"], size)
            # [13주차 R1·R4] 그룹 안의 모든 주소점을 새 주소로 매핑
            aps = v.get("addr_points", [v["addr_point"]])
            for ap in aps:
                newpoint[ap] = new_vaddr + (ap - v["vaddr"])
            moved.append((v["name"], v["vaddr"], new_vaddr))
            self.log.append("[move] %s 0x%x -> 0x%x (%dB, addr_points %s)"
                            % (v["name"], v["vaddr"], new_vaddr, size,
                               ", ".join("0x%x->0x%x" % (ap, newpoint[ap]) for ap in aps)))
        self.vtsec_end = VTSEC_VA + len(vtsec)

        # ---- 2. 검사 코드 블롭 + 트램펄린 ----
        fast = os.environ.get("VTINT_FASTPATH", "1") != "0"   # 14주차 실험 변수(빠른 경로 켬/끔)
        blob, entry_va = build_check_blob(idval, self.runtime_dir,
                                          (VTSEC_VA, self.vtsec_end) if fast else None)
        check_va = entry_va
        self.log.append("[check] blob %dB, __vtint_check @ 0x%x" % (len(blob), check_va))
        code = bytearray(blob)
        while len(code) % 16:
            code.append(0x90)

        window_patches = []
        for site in self.cov["vcall_sites"]:
            tramp_va = CODE_VA + len(code)
            tramp = build_trampoline(
                site["base_reg"],
                bytes.fromhex(site["base_load_bytes"]),
                bytes.fromhex(site["slot_load_bytes"]),
                check_va, site["resume_vaddr"], tramp_va)
            code += tramp
            wlen = site["window_len"]
            rel = tramp_va - (site["window_vaddr"] + 5)
            patch = b"\xe9" + struct.pack("<i", rel) + b"\x90" * (wlen - 5)
            window_patches.append((site["window_vaddr"], patch))
            self.log.append("[hook] vcall@0x%x window@0x%x -> tramp@0x%x"
                            % (site["call_vaddr"], site["window_vaddr"], tramp_va))

        # ---- 3. vtable 참조(immediate) 패치 ----
        vref_patches = []
        for r in self.cov["vref_sites"]:
            new = newpoint.get(r["imm"])
            if new is None:
                continue
            insn = bytes.fromhex(r["insn_bytes"])
            oldle = struct.pack("<I", r["imm"] & 0xffffffff)
            idx = insn.find(oldle)
            if idx < 0:
                self.log.append("[warn] imm 0x%x not found in insn@0x%x" % (r["imm"], r["vaddr"]))
                continue
            vref_patches.append((r["vaddr"] + idx, struct.pack("<I", new & 0xffffffff)))
            self.log.append("[ref] @0x%x  0x%x -> 0x%x" % (r["vaddr"], r["imm"], new))

        # ---- 3b. [13주차 R1·R8] 데이터 안의 vtable 주소(VTT, 상수 초기화된 전역 객체) 패치 ----
        for d in self.cov.get("data_ref_sites", []):
            new = newpoint.get(d["value"])
            if new is None:
                continue
            vref_patches.append((d["vaddr"], struct.pack("<Q", new)))
            self.log.append("[dref] %s@0x%x %s  0x%x -> 0x%x"
                            % (d["section"], d["vaddr"], d["symbol"], d["value"], new))

        # ---- 4. LIEF 로 세그먼트 추가 + 패치 ----
        b = lief.parse(self.in_path)
        b.add(_seg(VTSEC_VA, bytes(vtsec), execflag=False))
        b.add(_seg(CODE_VA, bytes(code), execflag=True))
        for (va, by) in window_patches + vref_patches:
            b.patch_address(va, list(by))
        b.write(out_path)
        os.chmod(out_path, 0o755)

        meta = {
            "id": "0x%016x" % idval,
            "vtsec_va": "0x%x" % VTSEC_VA,
            "code_va": "0x%x" % CODE_VA,
            "check_va": "0x%x" % check_va,
            "moved_vtables": [{"name": n, "old": "0x%x" % o, "new": "0x%x" % nv} for (n, o, nv) in moved],
            "hooked_vcalls": len(self.cov["vcall_sites"]),
            "patched_refs": len(vref_patches),
            "patched_data_refs": sum(1 for d in self.cov.get("data_ref_sites", [])
                                     if d["value"] in newpoint),
            "vtsec_size": len(vtsec),
        }
        return meta


def run(in_path, out_path, runtime_dir, fixed_id=None, allow_partial=False):
    cov = bitcover_run(in_path)
    rw = VRewriter(in_path, cov, runtime_dir, allow_partial=allow_partial)
    meta = rw.rewrite(out_path, fixed_id=fixed_id)
    return meta, rw.log


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    allow_partial = "--allow-partial" in sys.argv
    if len(args) < 2:
        print("usage: vrewriter.py <in_elf> <out_elf> [runtime_dir] [--allow-partial]", file=sys.stderr)
        sys.exit(2)
    rtd = args[2] if len(args) > 2 else os.path.join(os.path.dirname(__file__), "..", "runtime")
    try:
        meta, log = run(args[0], args[1], os.path.abspath(rtd), allow_partial=allow_partial)
    except UnsupportedInput as e:
        print("[VRewriter] 거부: %s" % e, file=sys.stderr)
        sys.exit(3)
    for l in log:
        print(l, file=sys.stderr)
    print(json.dumps(meta, indent=2, ensure_ascii=False))
    print("\n[VRewriter] 보호 바이너리 생성: %s" % args[1], file=sys.stderr)
