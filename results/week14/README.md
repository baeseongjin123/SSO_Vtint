# 14주차 본측정

[결과표·해석](EXPERIMENT_RESULTS.md)과 [그래프](figures/)는 기존 week14 자료입니다.
문서가 참조하는 아래 8개 파일은 현재 저장소에 없습니다.

- `bench_raw.csv`, `bench_summary.csv`
- `bench_env.txt`, `bench_run.log`
- `bench_meta_fast.json`, `bench_meta_slow.json`
- `pytest_fastpath0.txt`, `pytest_fastpath1.txt`

당시 실험자의 파일이 있다면 이 폴더에 추가하세요. Mac 벤치 CSV와 새 재측정값은 당시 본측정 원본을 대신하지 않습니다.
이는 문서에서 참조하는 자료의 누락 목록이며, 각 파일명 자체가 과제 필수라는 의미는 아닙니다.

새 측정 출력은 `results/local/week14/`이며 `VTINT_BENCH_DIR`로 변경할 수 있습니다.
`python3 results/week14/figures/make_figures.py`는 기존 본측정 `bench_raw.csv`가 없으면 그림을 변경하지 않고 종료합니다.
