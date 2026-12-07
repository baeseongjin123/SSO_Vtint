// VTint 런타임 검사 루틴 (freestanding, libc 비의존 · raw syscall).
//
// VRewriter 가 이 .text 바이트를 바이너리 안의 새 실행 세그먼트에 주입한다.
// 각 가상 호출 직전 트램펄린이 vtable base 포인터를 rdi 로 넘겨 호출한다:
//      __vtint_check(vtbl)
//
// 두 가지 검사(논문 IV·V장, 3팀 포인트):
//   (1) READONLY : vtbl 이 속한 매핑이 쓰기 가능하면 탈락
//                  → vtable injection(힙 가짜 테이블) 차단
//   (2) ID       : vtbl 의 페이지 선두 8바이트가 주입 ID 와 다르면 탈락
//                  → 읽기 전용이지만 vtable 이 아닌 .rodata 재사용 차단
// 통과하면 그대로 복귀하여 원래 가상 호출을 수행한다.
//
// [13주차 수정]
//   R10 빠른 경로 : vtbl 이 VRewriter 가 만든 vtsec [VTSEC_START, VTSEC_END) 안이면
//                   /proc/self/maps 를 읽지 않는다. vtsec 은 R 권한 LOAD 세그먼트라 쓰기 불가가
//                   보장되므로 ID 만 본다. (fd 고갈·/proc 없음에서도 정상 호출이 동작, 호출당 비용 감소)
//   R2·R9 maps 읽기 : 64KB 스택 버퍼에 한 번에 읽던 것을 512B 버퍼로 끝까지 반복 읽으며
//                   문자 단위로 줄을 파싱한다. 스택 사용 < 1KB, maps 크기 제한 없음.
//   R11 페일세이프(원논문 V-F) : ID 가 틀려도 vtbl 이 '다른 파일'(보호되지 않은 .so 등)의
//                   매핑이면 READONLY 검사만 적용하고 통과. 이 실행 파일 자신의 매핑이나
//                   익명 매핑(힙·mmap)은 지금처럼 ID 로 탈락.
//
// 빌드: gcc -DVTINT_ID=0x... -DVTSEC_START=0x... -DVTSEC_END=0x... -ffreestanding -fno-pic \
//           -fno-stack-protector -fcf-protection=none -fno-asynchronous-unwind-tables \
//           -fno-builtin -nostdlib -Os ...
#ifndef VTINT_ID
#define VTINT_ID 0x1122334455667788UL
#endif
#ifndef VTSEC_START          // 정의 안 되면 빠른 경로 없음 (단위 테스트 하네스)
#define VTSEC_START 0UL
#define VTSEC_END   0UL
#endif

typedef unsigned long u64;
typedef long i64;

// ---- raw syscalls (x86-64) -------------------------------------------------
static inline i64 sys3(i64 n, i64 a, i64 b, i64 c) {
    i64 ret;
    __asm__ volatile("syscall"
                     : "=a"(ret)
                     : "a"(n), "D"(a), "S"(b), "d"(c)
                     : "rcx", "r11", "memory");
    return ret;
}
#define SYS_read   0
#define SYS_write  1
#define SYS_open   2
#define SYS_close  3
#define SYS_exit   60

static inline i64 k_open(const char* p, i64 flags) { return sys3(SYS_open,(i64)p,flags,0); }
static inline i64 k_read(i64 fd, void* b, i64 n)   { return sys3(SYS_read,fd,(i64)b,n); }
static inline i64 k_write(i64 fd, const void* b, i64 n){ return sys3(SYS_write,fd,(i64)b,n); }
static inline void k_exit(i64 c) { sys3(SYS_exit,c,0,0); __builtin_unreachable(); }

// ---- 작은 유틸 --------------------------------------------------------------
static i64 slen(const char* s){ i64 n=0; while(s[n]) n++; return n; }
static void emit(const char* s){ k_write(2, s, slen(s)); }

// u64 -> "0x...." (16자리) ; buf 는 최소 19바이트
static void hex64(u64 v, char* buf){
    const char* d="0123456789abcdef";
    buf[0]='0'; buf[1]='x';
    for(int i=0;i<16;i++) buf[2+i]=d[(v>>((15-i)*4))&0xf];
    buf[18]=0;
}

static int hexval(char c){
    if(c>='0'&&c<='9') return c-'0';
    if(c>='a'&&c<='f') return c-'a'+10;
    if(c>='A'&&c<='F') return c-'A'+10;
    return -1;
}

// 탐지 보고 후 종료코드 99.
static void detected(const char* which, u64 vfptr, const char* region){
    emit("VTINT DETECTED ");
    emit(which);
    emit(" vfptr=");
    char hb[20]; hex64(vfptr, hb); emit(hb);
    emit(" region=["); emit(region); emit("]\n");
    k_exit(99);
}

// ---- /proc/self/maps 스트리밍 파서 -----------------------------------------
// 줄 형식: "start-end perms offset dev inode      path"
//           필드 0    1   2     3     4     5    6
typedef struct {
    u64 s, e, dev, ino;
    char perms[5];
    int found;
} mapent;

typedef struct {
    int field, tok, bad, pi;
    u64 s, e, dev, ino;
    char perms[5];
} lineparse;

static void lp_reset(lineparse* L){
    L->field=0; L->tok=0; L->bad=0; L->pi=0;
    L->s=L->e=L->dev=L->ino=0;
    for(int i=0;i<5;i++) L->perms[i]=0;
}

static void lp_take(const lineparse* L, mapent* m){
    m->s=L->s; m->e=L->e; m->dev=L->dev; m->ino=L->ino;
    for(int i=0;i<5;i++) m->perms[i]=L->perms[i];
    m->perms[4]=0;
    m->found=1;
}

// 반환: 0 = maps 를 열지 못함, 1 = 읽음 (t/o 의 found 로 결과 판단)
//   t : vtbl 이 속한 매핑,  o : 이 검사 루틴(= 보호된 실행 파일) 자신의 매핑
static int scan_maps(u64 vtbl, u64 self, mapent* t, mapent* o){
    char buf[512];
    t->found=0; o->found=0;
    i64 fd = k_open("/proc/self/maps", 0 /*O_RDONLY*/);
    if(fd < 0) return 0;
    lineparse L; lp_reset(&L);
    int done = 0;
    while(!done){
        i64 r = k_read(fd, buf, (i64)sizeof(buf));
        if(r <= 0) break;
        for(i64 k=0; k<r && !done; k++){
            char c = buf[k];
            if(c=='\n'){
                if(!L.bad && L.field>=5){
                    if(!t->found && vtbl>=L.s && vtbl<L.e) lp_take(&L, t);
                    if(!o->found && self>=L.s && self<L.e) lp_take(&L, o);
                    if(t->found && o->found) done = 1;
                }
                lp_reset(&L);
                continue;
            }
            if(L.bad || L.field>=6) continue;          // 경로(path)나 깨진 줄은 무시
            if(L.field==0 && c=='-'){ L.field=1; L.tok=0; continue; }
            if(c==' '){ if(L.tok){ L.field++; L.tok=0; } continue; }
            L.tok++;
            int h;
            switch(L.field){
            case 0: h=hexval(c); if(h<0) L.bad=1; else L.s=(L.s<<4)|h; break;
            case 1: h=hexval(c); if(h<0) L.bad=1; else L.e=(L.e<<4)|h; break;
            case 2: if(L.pi<4) L.perms[L.pi++]=c; break;
            case 3: break;                               // offset
            case 4: if(c!=':'){ h=hexval(c); if(h<0) L.bad=1; else L.dev=(L.dev<<4)|h; } break;
            case 5: if(c>='0'&&c<='9') L.ino=L.ino*10+(c-'0'); else L.bad=1; break;
            }
        }
    }
    sys3(SYS_close, fd, 0, 0);
    return 1;
}

// ---- 진입점 ----------------------------------------------------------------
// 반드시 .text 맨 앞(오프셋 0)에 오도록 다른 외부 호출 없이 단일 함수로 유지.
__attribute__((used, noinline))
void __vtint_check(u64 vtbl){
    // [R10] 빠른 경로: VRewriter 가 만든 읽기 전용 vtsec 안 → ID 만 확인
    if(vtbl >= (u64)VTSEC_START && vtbl < (u64)VTSEC_END){
        if(*(volatile u64*)(vtbl & ~((u64)0xFFF)) == (u64)VTINT_ID) return;
        detected("ID", vtbl, "vtsec");
    }

    mapent t, o;
    if(!scan_maps(vtbl, (u64)&__vtint_check, &t, &o)){
        // maps 를 못 읽으면(fd 고갈, /proc 없음) 쓰기 여부를 알 수 없음 → 안전하게 탈락(fail-closed)
        detected("READONLY", vtbl, "maps-unavailable");
    }
    if(!t.found){
        // 매핑을 못 찾으면 안전하게 탈락 처리
        detected("READONLY", vtbl, "unmapped");
    }

    // (1) READONLY 검사: 쓰기 가능('w')이면 주입으로 판단
    if(t.perms[1]=='w'){
        detected("READONLY", vtbl, t.perms);
    }
    if(t.perms[0]!='r'){
        // 읽을 수 없는 페이지 → ID 를 읽다 죽지 않도록 여기서 탈락
        detected("ID", vtbl, t.perms);
    }

    // (2) ID 검사: 페이지 선두 8바이트 == 주입 ID ?
    u64 page = vtbl & ~((u64)0xFFF);
    u64 id = *(volatile u64*)page;
    if(id != (u64)VTINT_ID){
        // [R11] 페일세이프(원논문 V-F): 파일 매핑(inode≠0)이고 이 실행 파일과 다른 파일이면
        //       VTint 로 보호되지 않은 모듈(.so)의 vtable → ID 를 요구하지 않는다(READONLY 는 이미 통과).
#ifndef VTINT_NO_FAILSAFE   // 비교 실험용: -DVTINT_NO_FAILSAFE 로 빌드하면 12주차처럼 페일세이프 없음
        if(t.ino != 0 && o.found && (t.ino != o.ino || t.dev != o.dev)) return;
#endif
        detected("ID", vtbl, t.perms);
    }
    // 두 검사 통과 → 아무 일 없이 복귀하여 원래 가상 호출 수행
}
