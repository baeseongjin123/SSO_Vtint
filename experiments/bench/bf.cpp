#include "b.h"
long B::f(long x){ return x+1; } B::~B(){}
long D::f(long x){ return x+2; }
B* mk(){ return new D(); }
