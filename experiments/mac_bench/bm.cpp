#include <cstdio>
#include <cstdlib>
#include <ctime>
#include "b.h"
int main(int c, char** v){
  long n = c>1 ? atol(v[1]) : 1000000;
  B* p = mk(); long s=0;
  timespec a,b; clock_gettime(CLOCK_MONOTONIC,&a);
  for(long i=0;i<n;i++) s += p->f(i);
  clock_gettime(CLOCK_MONOTONIC,&b);
  double ns = ((b.tv_sec-a.tv_sec)*1e9 + (b.tv_nsec-a.tv_nsec))/n;
  printf("%ld %.2f\n", s, ns);
}
