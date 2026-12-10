- 구 4저장소 배치(`legacy`: `kapa_edu_1`, `kapa_edu_2`, `kapa_skills`, `kapa_knowledge` checkout)를 제거했다. `kapa_exam-first-second-shared`만 지원하며 `KAPA_LAYOUT=legacy`나 `kapa_exam` 없이 `kapa_edu_1/2` checkout만 있는 작업공간은 새 작업공간에 `kapa-mcp-setup`을 실행하라는 `ConfigurationError`로 시작을 거부한다.
  문항 ID `edu/<1|2>/…`, 문서 ID `kapa_edu_1|2:<경로>` 별칭, 도구 출력 필드, `_BUILD_HASHES`, 번들 핀은 바뀌지 않았다. 조판 job 기록에는 이제 항상 `source_layout`이 들어간다.
- `kapa-mcp-setup --update`의 `pacappkor` → `kapanet-dev` origin 이전 경로를 제거했다. origin이 핀 URL과 다르면 항상 거부한다.
- 후보 스테이징의 A 슬롯(0.2.1 PyPI wheel 기준선)을 제거했다. `tools/stage_candidate.py`의 `BASELINE`이 `None`인 동안 B(후보)만 준비·시험하고, `kapa_exam` 배치로 게시된 이전 릴리스를 `BASELINE`에 지정하면 A→B→A 리허설을 다시 수행한다.
- 작업 디렉터리 쓰기 금지 목록(`PROTECTED_CHECKOUTS`)은 제거된 배치의 `kapa_edu_1`·`kapa_edu_2` 디렉터리도 계속 포함한다(읽지도 쓰지도 않음).
