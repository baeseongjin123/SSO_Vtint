# 고정 사례 3종

`victim.cpp`의 `normal`, `inject`, `rodata`가 11주차 정상·위반·경계 사례입니다.
`factory.cpp`와 `common.h`가 공통 정의·객체 생성을 제공합니다.
원본 C++ 소스·`fixed_cases.json`·`SHA256SUMS`를 그대로 보존했습니다.

저장소 루트에서:

```bash
(cd cases/fixed && sha256sum -c SHA256SUMS)
bash tests/build.sh
bash run.sh
bash test.sh tests/test_fixed_cases.py
```
