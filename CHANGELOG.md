<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 변경 기록

## [Unreleased]

## [0.3.2]

- U4 실호스트 시험이 GitHub 커밋 고정 마켓플레이스로 A→B→고정 A를 실제로 수행하도록 고쳤다. `v0.3.1`의 첫 U4 실행(run 48716130080)은 두 행 모두 B 재등록(`claude plugin marketplace add kapanet-dev/kapa_skills#<B>`)에서 실패했다. Claude Code 2.1.341은 첫 등록 때 사용자 설정 `extraKnownMarketplaces`에 GitHub 출처와 커밋을 선언하고, 다른 커밋의 재등록을 `declared`로 거부한다. 이제 `marketplace remove`(플러그인 옵션·데이터 삭제) 대신 선언된 커밋만 바꾼 뒤 다시 등록하고, 갱신·재설치 뒤에도 `python` 옵션과 플러그인 데이터 디렉터리가 남는지 확인한다.
  깨끗한 HOME에는 `core.longpaths=true` 전역 git 설정을 두어 Windows에서 두 CLI의 마켓플레이스 clone이 긴 경로로 실패하지 않게 했다(Codex는 `GIT_CONFIG_*` 환경 변수를 넘기지 않는다).
  이 때문에 `v0.3.1`은 게시하지 않았고, 0.3.0·0.3.1 변경은 0.3.2로 처음 배포된다.

## [0.3.1] (태그만, 미게시)

- U4 워크플로 두 개(`update-u4.yml`, `authorize-u4.yml`)의 YAML 문법 오류(따옴표 없는 `run:` 값 안의 `: `)를 고쳤다. 이 오류 때문에 `v0.3.0` 태그에서 U4를 실행할 수 없어 0.3.0은 게시하지 않았고, 아래 0.3.0 변경은 0.3.1로 처음 배포된다. 모든 워크플로의 이런 값을 잡는 시험을 추가했다.

## [0.3.0] (태그만, 미게시)

- 비교 색인과 knowledge 잠금에 맞춰 설치 핀을 갱신하고, 보호 태그 후보의 wheel·의존성·원본 네 곳을 시험용 artifact로 보관합니다. 별도 보호 U4 실행과 불변 Release 검증을 통과한 동일 wheel만 운영 게시 대상으로 허용합니다.
- Codex 게이트 중앙 워크플로 고정 SHA 갱신(보안 검토 완료 요구)
- 기본 레이아웃과 번들 핀을 `kapa_exam-first-second-shared`(`kapa_exam`, `kapa_skills`, `kapa_knowledge`)로 전환했다(마이그레이션 3단계). `KAPA_LAYOUT` 기본값도 같다. 문서·문항 ID와 `kapa_edu_1|2` 별칭은 그대로다.
- 설치 기본 경로를 PyPI의 `kapa-mcp==0.2.1`로 전환하고, 클라이언트별 등록·실제 문항 조회·제거와 Windows 릴리스 번들의 SHA-256 확인 절차를 갱신한다.
- README에 PyPI 버전·다운로드 및 MCP Registry 배지를 추가한다.
- 설치 안내의 터미널 사용과 작업 폴더를 명확히 하고 각 명령 블록의 환경을 복원합니다.
- README·Pages를 설치·문제 해결 안내로 역할을 좁히고 역할 선택·공지는 kapanet-dev 허브로 연결했다. 기본 로컬 `kapa`와 선택 `kapa-data`(별도 로컬 stdio 등록)의 구분, 조회 0건과 ACTIVE 스냅샷 부재·손상의 구분, 서버 간 호출·자격 공유·거래 자동 근거 편입·공개 endpoint·네트워크 대체 조회가 없다는 점과 호스트별 별도 설정을 명시했다. 문서만 변경.
- 시험 원본 레이아웃 어댑터를 추가했다. 핀 목록(`upstream_pins.json`)에 `layout` 표기가 필수가 되었고, 기본값은 기존 4저장소(`legacy`) 그대로다.
  `KAPA_LAYOUT=kapa_exam-first-second-shared`(또는 `kapa-mcp-setup --pins <파일>`)로 `kapa_exam/first|second`와 `shared/tools/build.py`·`shared/latex/kapa-exam.sty`를 읽는 3저장소 배치를 명시적으로 고를 수 있다.
  문항 ID `edu/<1|2>/…`, 문서 ID `kapa_edu_1|2:<경로>`, 증거 묶음 앵커, 조판 스냅숏 경로와 `plan.source_hashes` 키(`tools/build.py`, `latex/kapa-exam.sty`)는 두 레이아웃에서 같다. `_BUILD_HASHES` 값은 바뀌지 않았다.
  `kapa-mcp-setup`은 두 배치 모두(`legacy` 포함) `KAPA_LAYOUT`을 항상 출력하므로, 셸에 남은 이전 값이 설치된 핀 목록의 배치를 덮어쓰지 못한다.
- 업데이트 계약 v2(3핀 `kapa_exam` 배치)를 staging에 연결했습니다. 행(운영체제·아키텍처)마다 그 플랫폼의 의존 wheel을 따로 받고, workflow가 만든 `payload.v2.json`을 허브 검증기 사본으로 확인합니다. U4 시험 승인은 한 번만 쓸 수 있고 운영 기동 권한이 아니며, v2 게시는 코드에서 꺼져 있습니다.
- 문항 출력에 원본·개정 기준 시점 표시를 추가했다(관리자 결정 2026-12-10). `kapa_read_question`과 `kapa_search_questions`의 각 문항에 추가 필드 `basis`(`kind: "original"`, `standard: "exam_time"`, `as_of: null`, `note`, `note_en`, `reference`)가 붙으며 기존 필드는 그대로다. 어댑터는 원본 문항만 읽고 개정 대장은 읽지 않는다.
  회차·단일 문항 조판과 선택 조판 계획의 PDF는 회차 제목 아래에 kapa_exam(092341f)과 같은 원본 안내를 인쇄한다. 회차·단일 조판은 job 사본 `build.py`의 검토된 회차 제목 문자열 뒤에만 안내를 덧붙이며, 원본 checkout·`_BUILD_HASHES`·핀은 바뀌지 않는다. 서버 instructions와 문항·조판 도구 설명도 이 기준을 사용자에게 밝히도록 안내한다.
- 구 4저장소 배치(`legacy`: `kapa_edu_1`, `kapa_edu_2`, `kapa_skills`, `kapa_knowledge` checkout)를 제거했다. `kapa_exam-first-second-shared`만 지원하며 `KAPA_LAYOUT=legacy`나 `kapa_exam` 없이 `kapa_edu_1/2` checkout만 있는 작업공간은 새 작업공간에 `kapa-mcp-setup`을 실행하라는 `ConfigurationError`로 시작을 거부한다.
  문항 ID `edu/<1|2>/…`, 문서 ID `kapa_edu_1|2:<경로>` 별칭, 도구 출력 필드, `_BUILD_HASHES`, 번들 핀은 바뀌지 않았다. 조판 job 기록에는 이제 항상 `source_layout`이 들어간다.
- `kapa-mcp-setup --update`의 `pacappkor` → `kapanet-dev` origin 이전 경로를 제거했다. origin이 핀 URL과 다르면 항상 거부한다.
- 후보 스테이징의 A 슬롯(0.2.1 PyPI wheel 기준선)을 제거했다. `tools/stage_candidate.py`의 `BASELINE`이 `None`인 동안 B(후보)만 준비·시험하고, `kapa_exam` 배치로 게시된 이전 릴리스를 `BASELINE`에 지정하면 A→B→A 리허설을 다시 수행한다.
- 작업 디렉터리 쓰기 금지 목록(`PROTECTED_CHECKOUTS`)은 제거된 배치의 `kapa_edu_1`·`kapa_edu_2` 디렉터리도 계속 포함한다(읽지도 쓰지도 않음).
- Make the compiler-descendant timeout test wait for child-process readiness before asserting descendant termination.
- 기존 라우팅은 그대로 두고, 고정 Git 커밋으로 토지 비교 후보·페이지·관계·원문 범위를 읽는 전용 도구를 추가했다.
- 보호 U4 리허설 `update-u4.yml`(승인 1회 원격 claim → Linux·Windows 실호스트 행 → 허브 `verify_reports` 후 `u4-<run>-<attempt>` 증거)과 발급 `authorize-u4.yml`, 실호스트 도구 `tools/u4_host.py`를 추가했습니다. 게시는 여전히 꺼져 있습니다.
- 비공식 프로젝트와 기관 무관·무보증 고지를 추가했다.
- 업데이트 계약 v2 승격 기록이 보호된 현재 운영 기록(공개된 불변 Release의 `promotion.v2.json`, 승인 digest로 확인)을 기준으로
  sequence 재사용·하강, 철회 목록 축소, 현재 운영 세트를 철회하지 않는 롤백을 거부합니다(허브 검증기 사본 갱신). v2 게시는 여전히 코드에서 꺼져 있습니다.
- 병합된 허브·MCP·U4 SHA 조합을 다시 대조한 뒤 계약 v2 게시 스위치(`V2_PUBLICATION`)를 켜고, U4 행·발급 job에 `contents: read`를 더하고, RELEASING을 실제 승인·환경 설정과 운영 기록 digest에 맞게 고쳤습니다.

## [0.2.1]

- Windows 파일럿용 로컬 stdio MCPB 0.4 manifest와 uv/Python 3.12 잠금 실행을 추가한다.
- 허용 목록 기반 재현 빌드, 해시가 포함된 Registry 메타데이터 생성 및 비활성 릴리스 워크플로 초안을 추가한다. 릴리스와 Registry 등록은 하지 않는다.
- 변경 기록 조각 도구: 기존 Unreleased 항목 안의 들여쓴 `  ## ` 소제목을 섹션 끝으로 오인해 새 항목을 기존 항목 중간에 끼워 넣던 문제를 고쳤다.
- Codex 리뷰 게이트 호출을 `pull_request_target`으로 바꿔 상태 쓰기를 기본 브랜치 워크플로에서만 하도록 했다.
- Codex 리뷰 상태를 `codex-review` 커밋 상태로 기록하는 게이트 호출 워크플로를 추가한다(중앙 워크플로 SHA 고정).
- PR에서 문서 입력이 그대로면 문서 빌드를 생략하고, 잠금된 테스트 의존성과 문서 설치 패키지를 캐시한다.
- Codex 리뷰 게이트를 승인 신호(👍·무지적 리뷰)를 인식하는 중앙 버전으로 갱신했다.
- 한국어 설치 사이트를 기본으로 제공하고, rc.2 설치와 rc.1 보관 경로의 커밋·해시를 분리하며 실제 문항 조회 및 클라이언트별 제거 방법을 안내한다.
- Windows와 macOS/Linux의 KAPA MCP 설치를 경로 입력 없는 복사·붙여넣기 절차로 바꾸고, 번들 해시 확인, 클라이언트 등록·제거 및 실제 기출문항 조회 검증을 안내한다.
- MCPB 프리릴리스 다운로드·해시 확인·Claude Desktop 설치 및 Codex 등록 안내를 갱신한다.
- MCPB에 인용표 모듈을 포함해 서버 시작 오류를 수정하고, 패키지 파일 누락을 테스트에서 검출한다.
- 릴리스 태그 검증과 PyPI/TestPyPI Trusted Publishing, 프로덕션 게시 후 MCP Registry 등록 절차를 추가한다.
- 빌드한 wheel의 모듈·데이터와 설치 후 stdio 초기화를 검사하고, PyPI 게시 후 설치 경로를 문서화한다.
- 변경 기록 조각과 CI 검사, Codespaces 개발 환경, Dependabot 주간 업데이트를 추가한다.
- 문제의 LaTeX 표 줄바꿈을 UNC 경로로 오인해 본문을 차단하던 오류를 수정했습니다. 실제 UNC 공유 경로와 Windows 장치 경로는 슬래시와 역슬래시가 섞인 경우에도 계속 차단합니다.
