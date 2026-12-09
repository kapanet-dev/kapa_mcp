- 시험 원본 레이아웃 어댑터를 추가했다. 핀 목록(`upstream_pins.json`)에 `layout` 표기가 필수가 되었고, 기본값은 기존 4저장소(`legacy`) 그대로다.
  `KAPA_LAYOUT=kapa_exam-first-second-shared`(또는 `kapa-mcp-setup --pins <파일>`)로 `kapa_exam/first|second`와 `shared/tools/build.py`·`shared/latex/kapa-exam.sty`를 읽는 3저장소 배치를 명시적으로 고를 수 있다.
  문항 ID `edu/<1|2>/…`, 문서 ID `kapa_edu_1|2:<경로>`, 증거 묶음 앵커, 조판 스냅숏 경로와 `plan.source_hashes` 키(`tools/build.py`, `latex/kapa-exam.sty`)는 두 레이아웃에서 같다. `_BUILD_HASHES` 값은 바뀌지 않았다.
  `kapa-mcp-setup`은 두 배치 모두(`legacy` 포함) `KAPA_LAYOUT`을 항상 출력하므로, 셸에 남은 이전 값이 설치된 핀 목록의 배치를 덮어쓰지 못한다.
