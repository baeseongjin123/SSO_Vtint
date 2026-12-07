struct B { virtual long f(long x); virtual ~B(); };
struct D : B { long f(long x) override; };
B* mk();
