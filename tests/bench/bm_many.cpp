// 14주차 실험 (선택) 두 번째 입력: vtable 이 많을 때(vtsec 약 16KB, 여러 페이지)
// 가상 호출 1회당 비용이 달라지는지 본다. tests/progs/fp_many.cpp 와 같은 클래스 구성.
//   bm_many <호출 수>   → "<합계> <ns/호출>"
// 가장 뒤(Big<199>)에 배치될 객체 하나로 같은 가상 함수를 반복 호출한다.
#include <cstdio>
#include <cstdlib>
#include <ctime>
#include <utility>
struct BigBase { virtual long f0(long x) { return x - 1; } virtual ~BigBase() {} };
template <int N> struct Big : BigBase {
    long f0(long x) override { return x + N; }
    virtual long f1() { return N + 1; } virtual long f2() { return N + 2; }
    virtual long f3() { return N + 3; } virtual long f4() { return N + 4; }
    virtual long f5() { return N + 5; } virtual long f6() { return N + 6; }
};
constexpr int kCount = 200;  // vtable 하나 약 80B → 약 16KB
template <int... Is>
static void make_all(BigBase** out, std::integer_sequence<int, Is...>) { ((out[Is] = new Big<Is>()), ...); }
int main(int c, char** v) {
    long n = c > 1 ? atol(v[1]) : 1000000;
    static BigBase* objs[kCount];
    make_all(objs, std::make_integer_sequence<int, kCount>{});
    BigBase* p = objs[kCount - 1]; long s = 0;
    timespec a, b; clock_gettime(CLOCK_MONOTONIC, &a);
    for (long i = 0; i < n; i++) s += p->f0(i);
    clock_gettime(CLOCK_MONOTONIC, &b);
    double ns = ((b.tv_sec - a.tv_sec) * 1e9 + (b.tv_nsec - a.tv_nsec)) / n;
    printf("%ld %.2f\n", s, ns);
}
