#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ELFParser  (논문의 PEParser 를 ELF 에 대응)

역할: 컴파일된 ELF(exe)를 파싱하여 '후보 vtable' 과 읽기 전용 섹션 정보를 뽑는다.

논문(III-C)의 vtable 식별 원리:
  - vtable 주소는 생성자에서 쓰이고, 엔트리는 모두 가상 함수 포인터다.
  - 따라서 "코드 섹션을 가리키는 포인터들의 배열" 이 곧 후보 vtable 이다.
ELF(-no-pie)에서는 포인터가 절대주소로 섹션 바이트에 박혀 있으므로,
읽기 전용 섹션을 8바이트 단위로 훑어 '.text 를 가리키는 포인터 배열' 을 찾는다.
(심볼이 남아 있으면 _ZTV* 이름을 붙여 보고에 활용 — 식별 자체는 스캔으로 수행)

Itanium C++ ABI vtable 레이아웃:
   [ offset-to-top(8) ][ typeinfo ptr(8) ][ fnptr0 ][ fnptr1 ] ...
   vfptr(객체에 저장되는 값) = 테이블시작 + 16  (= address point)
"""
import sys, json, struct
from elftools.elf.elffile import ELFFile


def _u64(b, off):
    return struct.unpack_from("<Q", b, off)[0]


class ELFParser:
    def __init__(self, path):
        self.path = path
        self.f = open(path, "rb")
        self.elf = ELFFile(self.f)
        self.is_pie = (self.elf.header["e_type"] == "ET_DYN")
        self.sections = []      # [(name, addr, size, flags, data)]
        self.text_ranges = []   # [(start,end)] 실행 섹션
        self.ro_ranges = []     # [(name,start,end)] 읽기전용(비실행) 섹션
        self._load_sections()
        self.symbols = self._load_symbols()

    def _load_sections(self):
        for s in self.elf.iter_sections():
            h = s.header
            if h["sh_type"] == "SHT_NOBITS":
                continue
            addr = h["sh_addr"]
            if addr == 0:
                continue
            flags = h["sh_flags"]
            data = s.data()
            self.sections.append((s.name, addr, h["sh_size"], flags, data))
            SHF_WRITE, SHF_EXEC, SHF_ALLOC = 0x1, 0x4, 0x2
            if not (flags & SHF_ALLOC):
                continue
            if flags & SHF_EXEC:
                self.text_ranges.append((addr, addr + h["sh_size"]))
            elif not (flags & SHF_WRITE):
                # 읽기 전용 비실행 (.rodata 등)
                self.ro_ranges.append((s.name, addr, addr + h["sh_size"]))
            # .data.rel.ro 는 WRITE 플래그가 있으나 RELRO 로 런타임 읽기전용.
            # vtable(-no-pie)은 .rodata 에 오므로 여기선 .rodata 중심으로 스캔.

    def _load_symbols(self):
        syms = {}
        self.symlist = []       # [(name, value, size)]  — vtable 그룹 크기(st_size) 용
        for secname in (".symtab", ".dynsym"):
            sec = self.elf.get_section_by_name(secname)
            if not sec:
                continue
            for sym in sec.iter_symbols():
                v = sym["st_value"]
                if v and sym.name:
                    syms.setdefault(v, sym.name)
                    self.symlist.append((sym.name, v, sym["st_size"]))
        return syms

    def _ro_section_of(self, addr, size):
        """[addr, addr+size) 가 통째로 들어 있는 읽기 전용(비실행·비쓰기) 섹션."""
        for (name, s, e) in self.ro_ranges:
            if s <= addr and addr + size <= e:
                _, base, data = self._section_of(s)
                return name, base, data
        return None, None, None

    def in_text(self, addr):
        return any(s <= addr < e for (s, e) in self.text_ranges)

    def _section_of(self, addr):
        for (name, a, size, flags, data) in self.sections:
            if a <= addr < a + size:
                return name, a, data
        return None, None, None

    def find_candidate_vtables(self):
        """후보 vtable 그룹 식별.

        [13주차 R1·R4] 다중 상속·가상 상속 vtable 은 하나의 '그룹'이다.
            [vbase/vcall offset…][offset-to-top][typeinfo][fn…]   ← 1차 주소점
            [vcall offset…][offset-to-top(음수)][typeinfo][fn…]   ← 2차 주소점 …
        12주차 구현은 offset-to-top == 0 인 곳부터 잘라서
          (a) 가상 상속의 앞쪽 vbase/vcall offset 칸이 복사되지 않았고 (R1: 크래시)
          (b) 2·3차 주소점이 후보에서 빠져 생성자가 원래 .rodata 주소를 계속 썼다 (R4: ID 오탐).
        심볼이 있으면 _ZTV*(vtable)·_ZTC*(construction vtable) 의 st_size 로 그룹 전체를 잡고,
        그룹 안에서 typeinfo(_ZTI*) 포인터 바로 다음 칸을 모두 주소점으로 본다.
        심볼이 없으면(strip) 예전 패턴 스캔에 '이어지는 2차 테이블 묶기'를 더한 방식으로 대신한다.
        """
        groups = self._symbol_vtable_groups()
        if groups:
            return groups
        return self._scan_vtables()

    def _symbol_vtable_groups(self):
        ti_addrs = {v for (n, v, s) in self.symlist if n.startswith("_ZTI")}
        cands, seen = [], set()
        for (n, v, size) in sorted(self.symlist, key=lambda t: t[1]):
            if not (n.startswith("_ZTV") or n.startswith("_ZTC")) or size < 24 or v in seen:
                continue
            sec, base, data = self._ro_section_of(v, size)
            if sec is None:
                # 쓰기 가능 섹션(.data.rel.ro 의 copy relocation = libstdc++ vtable 사본 등)은 대상 아님
                continue
            seen.add(v)
            off0 = v - base
            q = lambda o: _u64(data, off0 + o)
            aps = [v + o + 8 for o in range(8, size - 8, 8) if q(o) in ti_addrs]
            if not aps:
                if q(0) == 0 and q(8) == 0 and self.in_text(q(16)):   # -fno-rtti: typeinfo 0
                    aps = [v + 16]
                else:
                    continue
            entries = []
            o = aps[0] - v
            while o + 8 <= size and (self.in_text(q(o)) or q(o) == 0):
                if q(o) in ti_addrs:
                    break
                entries.append(q(o))
                o += 8
            cands.append({
                "name": n,
                "vaddr": v,
                "addr_point": aps[0],
                "addr_points": aps,
                "size": size,
                "typeinfo": q(aps[0] - v - 8),
                "entries": entries,
                "section": sec,
                "source": "symbol",
            })
        return cands

    def _scan_vtables(self):
        """읽기 전용 섹션에서 '코드 포인터 배열' = 후보 vtable 탐색 (심볼 없는 경우)."""
        cands = []
        for (name, start, end) in self.ro_ranges:
            _, base, data = self._section_of(start)
            secbytes = data
            secbase = base
            n = len(secbytes)
            i = 0
            while i + 8 <= n:
                # Itanium vtable 패턴 시도: [0][typeinfo][fnptr+...]
                off_top = _u64(secbytes, i)
                if off_top != 0:
                    i += 8
                    continue
                if i + 16 > n:
                    break
                ti = _u64(secbytes, i + 8)   # typeinfo 포인터(코드가 아닌 데이터 가리킴)
                # 세 번째 슬롯부터 .text 포인터가 연속되면 vtable
                j = i + 16
                entries = []
                while j + 8 <= n:
                    val = _u64(secbytes, j)
                    if self.in_text(val):
                        entries.append(val)
                        j += 8
                    else:
                        break
                if entries and not self.in_text(ti):
                    vaddr = secbase + i
                    addr_point = vaddr + 16
                    aps = [addr_point]
                    # [13주차 R4] 바로 뒤에 [음수 offset-to-top][같은 typeinfo][코드 포인터…] 가
                    # 이어지면 다중 상속 2·3차 테이블 → 같은 그룹으로 묶는다.
                    while j + 24 <= n:
                        ott = _u64(secbytes, j)
                        if not (ott >= 1 << 63 and ott >= (1 << 64) - (1 << 20)):
                            break
                        if _u64(secbytes, j + 8) != ti or not self.in_text(_u64(secbytes, j + 16)):
                            break
                        aps.append(secbase + j + 16)
                        j += 16
                        while j + 8 <= n and self.in_text(_u64(secbytes, j)):
                            j += 8
                    cands.append({
                        "name": self.symbols.get(vaddr, "vtable@0x%x" % vaddr),
                        "vaddr": vaddr,
                        "addr_point": addr_point,
                        "addr_points": aps,
                        "size": (j - i),
                        "typeinfo": ti,
                        "entries": entries,
                        "section": name,
                        "source": "scan",
                    })
                    i = j  # 이 테이블 건너뜀
                else:
                    i += 8
        return cands

    def result(self):
        return {
            "path": self.path,
            "arch": self.elf.get_machine_arch(),
            "pie": self.is_pie,
            "entry": self.elf.header["e_entry"],
            "text_ranges": [[s, e] for (s, e) in self.text_ranges],
            "ro_sections": [{"name": n, "start": s, "end": e} for (n, s, e) in self.ro_ranges],
            "candidate_vtables": self.find_candidate_vtables(),
        }


def _hex(o):
    if isinstance(o, dict):
        return {k: _hex(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_hex(v) for v in o]
    if isinstance(o, int) and o > 0xffff:
        return "0x%x" % o
    return o


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: elfparser.py <elf>", file=sys.stderr); sys.exit(2)
    p = ELFParser(sys.argv[1])
    r = p.result()
    print(json.dumps(_hex(r), indent=2, ensure_ascii=False))
    print("\n[ELFParser] 후보 vtable %d 개 식별" % len(r["candidate_vtables"]), file=sys.stderr)
