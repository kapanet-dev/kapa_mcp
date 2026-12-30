<!-- SPDX-License-Identifier: AGPL-3.0-only -->
<!-- mcp-name: io.github.kapanet-dev/kapa-mcp -->
# Local KAPANET-DEV MCP adapter

> **비공식 프로젝트입니다.** 한국산업인력공단(Q-Net), 국토교통부, 한국감정평가사협회와 무관하며, 이들 기관의 승인·후원을 받지 않았습니다. 공식 정답·법령 해석·감정평가 결과를 보증하지 않으니 중요한 판단은 원문과 공식 자료로 확인하세요.
>
> *Unofficial project — not affiliated with or endorsed by HRDK (Q-Net), the Ministry of Land, Infrastructure and Transport (MOLIT), or the Korea Association of Property Appraisers.*

[![PyPI 버전](https://img.shields.io/pypi/v/kapa-mcp)](https://pypi.org/project/kapa-mcp/)
[![PyPI 월간 다운로드](https://img.shields.io/pypi/dm/kapa-mcp)](https://clickpy.clickhouse.com/dashboard/kapa-mcp)
[![PyPI 누적 다운로드](https://static.pepy.tech/badge/kapa-mcp)](https://clickpy.clickhouse.com/dashboard/kapa-mcp)
[![MCP Registry](https://img.shields.io/badge/MCP%20Registry-io.github.kapanet--dev%2Fkapa--mcp-blue)](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.kapanet-dev/kapa-mcp)
[![visitors](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/kapanet-dev/kapa_mcp/traffic/.traffic/badge-views.json)](https://github.com/kapanet-dev/kapa_mcp)
[![clones](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/kapanet-dev/kapa_mcp/traffic/.traffic/badge-clones.json)](https://github.com/kapanet-dev/kapa_mcp)

감정평가사 기출문제와 감정평가 실무 자료를 AI 클라이언트에서 읽는 로컬 MCP 어댑터입니다.
**[클라이언트별 설치](https://kapanet.dev/kapa_mcp/install/) → [버전·도구 22개·실제 문항 확인](https://kapanet.dev/kapa_mcp/maintenance/#verify-installation) → [제거](https://kapanet.dev/kapa_mcp/maintenance/#uninstall)**

[MCP 어댑터 유지보수 안내](MAINTENANCE.md) · [보안 취약점 비공개 신고](SECURITY.md)

이 저장소는 로컬 `kapa` MCP의 **설치와 문제 해결**을 담당합니다. 수험생·실무자·개발자별 시작 경로와 공지는 [KAPANET-DEV 허브](https://kapanet.dev/), 법령·실무 안내는 [kapa_skills](https://kapanet.dev/skills/), 범용 에이전트 도구 준비는 [agent-kit](https://github.com/kapanet-dev/agent-kit)을 보세요.

**기본은 로컬 `kapa` 하나입니다.** 아파트 거래 조회 서버 `kapa-data`는 [kapa_runtime](https://github.com/kapanet-dev/kapa_runtime#로컬-데이터-조회-mcp)의 **선택** 기능이며 이 설치 안내로 함께 설치·활성화되지 않습니다. 쓰려면 같은 클라이언트에 별도 로컬 stdio 서버로 따로 등록합니다. `kapa`는 `kapa-data` 없이 그대로 동작하고, 두 서버는 서로 호출하거나 자격증명을 공유하지 않으며 거래 조회 결과가 근거 묶음에 자동으로 들어가지 않습니다. 공개 HEAD·네트워크로 대체 조회하지 않으며 공개 endpoint·터널도 없습니다.

아파트 거래 자료는 전국 시군구별 수집을 목표로 서울부터 수집을 시작했습니다. 실제 조회 범위는 검증된 로컬 ACTIVE 스냅샷에 수록된 시군구와 계약월로 한정됩니다. 예를 들어 부산 해운대구를 조회할 때는 먼저 `get_data_coverage`로 해당 시군구와 계약월이 현재 로컬 스냅샷에 있는지 확인하세요. 범위 밖의 지역은 거래가 없다고 판단할 수 없습니다.

이 어댑터와 원본 저장소는 공개할 수 있지만 **로컬 전용 사용** 경계는 유지한다.
저장소 공개 여부는 접근 권한의 근거가 아니다. 공개 endpoint·터널 배포와 어댑터의
게시 기능은 제공하지 않는다. 기본 stdio와 명시적으로 켜는 인증된 loopback
Streamable HTTP를 제공하며 모델 API나 법령 API 키가 필요하지 않다.
소스 공개와 PyPI 패키지 배포는 별개다. 배포는 [관리자 릴리스 절차](docs/RELEASING.md)에서만 수행한다.
공개되었다고 해서 법적 정확성이나 공식 정답 지위를 보증하지 않는다.

## 범위와 계약

`Catalog`의 저장된 문항·지식·원문 조회와 `RenderManager`의 격리된 조판을
연결하는 독립 어댑터다. 원본 저장소는 읽기 전용 입력이다. 수집, 자동 최신화,
색인 재생성, 관계·검토 상태 변경, upstream CLI의 갱신 작업은 제공하지 않는다.
임의 파일 읽기나 shell 도구도 없다. 자격증명 파일을 읽거나 환경 전체를 출력하지 않는다.

`AGENTS.md`가 현재 모듈 계약이다. 0.2.0은 evidence bundle, 순서가 고정된 선택 조판
plan과 opt-in loopback HTTP를 추가한다. 검색 결과의 경고·revision·해시와 검토 상태를
그대로 전달한다. 재현 가능한 bundle도 법적 검증이나 근거의 완전성을 뜻하지 않는다.
과거 조문 원문 확인, FAQ의 공식 유권해석 인정, OAuth, 다중 사용자 ACL은 제공하지 않는다.

### 공시가격 자료 선택

조회 대상에 맞는 Hugging Face(HF) 저장소를 열고 데이터 카드에서 제공 연도와 지역, 가격 단위를 확인한다.

| 조회 대상 | HF 자료 |
| --- | --- |
| 표준지공시지가 | [standard-land](https://huggingface.co/datasets/kapanet-dev/kapa-official-prices-standard-land) |
| 표준주택가격 | [standard-house](https://huggingface.co/datasets/kapanet-dev/kapa-official-prices-standard-house) |
| 공동주택가격 | [apartment](https://huggingface.co/datasets/kapanet-dev/kapa-official-prices-apartment) |

개발판은 기존 22개 도구에 `kapa_get_official_prices`를 추가한다. 배포판 0.3.2에는 이 도구가 없다.
저장소 루트에서 서버와 같은 절대 경로로 `KAPA_WORKSPACE`를 설정한 뒤 한 번 실행한다.

```sh
uv run --frozen --with duckdb==1.5.6 python -m kapa_mcp.prices
```

준비 명령만 공개 HF에 접속한다. 고정 커밋의 train.parquet과 정렬된 JSON의 SHA-256을 각각 대조하고
`KAPA_WORKSPACE/.kapa-prices`의 유형별 JSON을 교체한다. 판본 변경 시 각 manifest와 스키마, 연도·지역·단위를
재검증하고 `prices.py`의 커밋 및 두 해시를 함께 검토한 후 다시 준비한다.

`kapa_get_official_prices({"kind":"apartment","year":2026,"sido":"서울특별시"})`처럼 호출한다.
kind는 위 표의 영문 유형, year는 2025 또는 2026이다. 시도 정식 명칭을 생략하면 17개 시도를 각각 반환한다.
1월 기준 시도별 건수(records)와 평균가격(mean_price)을 저장소 ID·판본·연도·단위와 함께 인용한다.
표준지는 원/㎡, 주택은 원/호다. 개별 물건 가격이나 개별공시지가·개별주택가격을 추정하지 않는다.
범위 밖(outside_coverage), 미설치·읽기 실패(unavailable), 검증 실패(invalid_snapshot)는 0건과 구분한다.
별도 kapa-data는 검증된 로컬 ACTIVE 실거래 자료만 조회한다.

## 설치와 실행

기본은 [PyPI](https://pypi.org/project/kapa-mcp/0.3.2/)의 `uvx --python 3.12 kapa-mcp==0.3.2`입니다. **[Windows PowerShell](docs/install.md#windows-powershell)** 또는 **[macOS / Linux bash·zsh](docs/install.md#macos-linux)** 준비 블록부터 [PyPI 설치](docs/install.md#pypi-install)까지 같은 터미널에 순서대로 붙여 넣으세요. 홈 아래에 공개 원본 세 곳(`kapa_exam`, `kapa_skills`, `kapa_knowledge`)과 별도의 조판 출력 폴더를 준비합니다. 경로를 손으로 바꾸거나 토큰을 만들지 않아도 됩니다. `KAPA_WORKSPACE` 또는 `KAPA_JOBS_DIR`가 빠지면 서버가 설정 오류로 종료됩니다.

| 사용할 클라이언트 | 원본 복제 후 선택할 단계 |
|---|---|
| Claude Desktop (Windows) | [PyPI 서버를 JSON에 등록](docs/install.md#claude-desktop-local-stdio) 또는 [MCPB 다운로드·SHA-256 확인·설치](docs/install.md#mcpb-pilot-windows) |
| Claude Desktop (macOS) | [PyPI 서버를 JSON에 등록](docs/install.md#claude-desktop-local-stdio) |
| Claude Code | [프로젝트에 CLI로 등록](docs/install.md#use-with-claude-code) |
| Codex | [CLI로 등록](docs/install.md#use-with-codex) |

[도구 22개와 실제 문항 1개 확인](docs/maintenance.md#verify-installation) · [업데이트](docs/maintenance.md#update) · [등록 제거](docs/maintenance.md#uninstall)

### 이전 설치에서 새 작업공간으로 이동하기

각 원본 폴더에서 `git remote get-url origin`으로 주소를 확인하세요. 설치기는 패키지에 지정된 주소와 정확히 일치하는 복제본만 사용합니다. 이전 `kapanet` 주소가 남아 있으면 `origin does not match` 오류가 납니다.

1. 기존 폴더와 조판 결과물을 보존하세요. 원격 주소나 설치 마커를 임의로 바꾸지 마세요.
2. 위의 운영체제별 준비 단계에서 비어 있는 새 전용 경로를 `KAPA_WORKSPACE`로, 별도 출력 폴더를 `KAPA_JOBS_DIR`로 지정하세요. [PyPI 설치](docs/install.md#pypi-install) 절차로 `kapanet-dev`의 세 원본을 새로 준비하세요.
3. 같은 두 경로로 클라이언트를 다시 등록하고 앱을 재시작하세요. [연결 확인](docs/maintenance.md#verify-installation) 절차로 서버 버전과 도구 목록을 확인하고 실제 기출문항을 읽어 보세요. 기존 근거 묶음과 조판 계획은 새 판본에서 다시 검증하세요.

### MCPB 설치 (Windows 선택 경로)

Windows용 번들은 [v0.3.2 릴리스](https://github.com/kapanet-dev/kapa_mcp/releases/tag/v0.3.2)에서 받으세요. 열기 전에 [설치 안내의 확인 블록](docs/install.md#mcpb-pilot-windows)으로 내려받은 파일의 SHA-256을 안내에 고정된 값과 대조하세요. 함께 받은 `.sha256` 파일만으로 확인을 마치지 마세요. 값이 다르면 설치를 중단하세요. 번들은 서명되지 않았고 Desktop 확장 설치·업데이트·제거는 아직 실환경에서 검증하지 않았습니다.

## MCP 인터페이스

PyPI `kapa-mcp==0.3.2` 서버는 `tools/list`에 아래 **22개** 도구를 제공합니다. 토지 비교 후보, 비교 페이지, 관계, 근거를 조회하는 네 도구도 포함됩니다.

| Tool | 계약 메서드 | 동작 |
|---|---|---|
| `kapa_list_repositories` | `Catalog.list_repositories` | 저장소 가용성 |
| `kapa_route_task` | `Catalog.route_task` | 업무 입구·원문 조회 경로 |
| `kapa_search_questions` | `Catalog.search_questions` | 문항 검색·페이지 |
| `kapa_read_question` | `Catalog.read_question` | 문항 원문과 기준 시점 표시(`basis`) |
| `kapa_search_knowledge` | `Catalog.search_knowledge` | 저장된 지식 검색 |
| `kapa_read_document` | `Catalog.read_document` | 허용 문서 페이지 |
| `kapa_get_relations` | `Catalog.get_relations` | knowledge 관계·검토 상태 |
| `kapa_get_comparisons` | `Catalog.get_comparisons` | 토지 비교 후보와 두 Git 커밋 |
| `kapa_read_skill_page` | `Catalog.read_skill_page` | 고정 ID 비교 페이지·실무자 안내 |
| `kapa_get_skill_relations` | `Catalog.get_skill_relations` | skills·비교 관계 한 홉 |
| `kapa_read_skill_evidence` | `Catalog.read_skill_evidence` | 색인에 고정된 원문 범위만 조회 |
| `kapa_read_material` | `Catalog.read_material` | FAQ·identity hold·고정 법령판본 메타데이터 |
| `kapa_start_render` | `RenderManager.start_render` | 격리 job 생성 |
| `kapa_get_job` | `RenderManager.get_job` | job 조회 |
| `kapa_get_artifact` | `RenderManager.get_artifact` | 허용 산출물 조회 |
| `kapa_create_evidence_bundle` | `WorkflowManager.create_bundle` | 원문 ID·해시·revision·근거 공백 고정 |
| `kapa_get_evidence_bundle` | `WorkflowManager.get_bundle` | 변경된 입력 거부·bundle 조회 |
| `kapa_render_citation_table` | `render_citation_table` | 검토자용 인용표 조회 (Markdown·CSV) |
| `kapa_validate_evidence_bundle` | `WorkflowManager.validate_bundle` | 재현성 검사·법적 검증과 구별 |
| `kapa_create_render_plan` | `RenderManager.create_plan` | 문항 순서·정답·지시문·근거 요구 고정 |
| `kapa_get_render_plan` | `RenderManager.get_plan` | 선택 조판 계획 조회 |
| `kapa_start_render_plan` | `RenderManager.start_render_plan` | 입력·근거 재검사 후 격리 조판 |

모든 조회 도구는 `readOnlyHint=true`, `destructiveHint=false`,
`idempotentHint=true`, `openWorldHint=false`다. `kapa_start_render`, bundle/plan 생성,
`kapa_start_render_plan`은 실제 쓰기이므로
`readOnlyHint=false`, `idempotentHint=false`다. annotations는 클라이언트용 힌트이며
접근 통제의 대체물이 아니다. `noanswers` 기본값은 `true`다.

선택 조판 전에는 `kapa_get_render_plan`으로 문항 순서와 정답 포함 여부를 확인하세요.
법령 조회의 기준일을 바꿔도 조판할 원본 문항과 공식 정답은 바뀌지 않습니다.

resources 목록에는 `kapa://entry`와 `kapa://catalog/repositories`가 있다.
entry는 업무 흐름과 tools fallback을, repositories는 저장소 목록을 제공한다.
원문은 `kapa_read_document(<repo>:<allowed-relative-path>)`, 문항은
`kapa_read_question(edu/<1|2>/<subject>/<round>/<seq>)`로 읽는다.
원문 resource template이나 revision 고정 URI를 구현했다고 주장하지 않는다.

**원본과 개정 문항의 기준 시점.** 이 어댑터는 원본 문항만 읽고 조판한다. 원본 문항은 출제 당시의
문구와 공식 정답을 그대로 보존하며 현행 법령·판례·기준과 다를 수 있다. 개정 문항은 개정 시점(대장의
기준일 `as_of`)의 최신 기준에 따른 것으로, 어댑터는 개정 대장(`first/revised/…`)을 읽거나 적용하지
않는다. 그래서 `kapa_read_question`과 `kapa_search_questions`의 각 문항에는 추가 필드
`basis`(`kind: "original"`, `standard: "exam_time"`, `as_of: null`, kapa_exam과 같은 한국어 `note`,
영어 `note_en`, 기준 문서 `reference`)가 붙는다. 회차·단일 문항 조판(`kapa_start_render`)과 선택 조판
계획의 PDF에는 회차 제목 아래에 같은 원본 안내가 인쇄된다. 회차·단일 조판은 job 사본의 `build.py`에서
회차 제목 문자열 뒤에만 안내를 덧붙이므로 원본 checkout과 `_BUILD_HASHES` 고정값은 바뀌지 않는다.
기준 문구의 원본: [kapa_exam 원본과 개정 문항의 기준 시점](https://github.com/kapanet-dev/kapa_exam/blob/main/first/revised/README.md#원본과-개정-문항의-기준-시점).
prompt `kapa_research_and_render(task)`는 선택 가능한 업무 양식이다.

서버 instructions는 위키 검색을 따로 요청하지 않아도 `kapa_route_task`부터
시작하고 입구·읽기 규칙·원문·관계를 확인하도록 안내한다. 조판 요청에는 조회 후
`kapa_start_render` → `kapa_get_job` → `kapa_get_artifact` 순서를 안내한다.
클라이언트가 instructions를 따르는지, 모든 근거를 조사했는지 강제하거나 보증하지 않는다.

### 토지 비교 파일럿

파일럿은 비교 자료의 수록 범위를 뜻합니다. 조회 결과는 수록된 토지 사례에서 검토할 후보이며, 모든 자산과 목적을 포괄하지 않습니다.

`kapa_route_task`는 기존과 같습니다. 별도 `kapa_get_comparisons({"task":"공익사업 보상 취득 토지"})`는
`comparisons`로 페이지 ID, 목적 후보, 확인 질문, 수록 범위와 리비전을 반환할 수 있습니다.
작업 순서와 판단 기준은 Skills 문서에서 확인합니다. MCP만 연결한 경우에도 후보의 각 ID를
`kapa_read_skill_page(page_id, revision)`에 전달하면 같은 판본의 문서를 읽을 수 있습니다.
후보의 `revision`은 `skills_revision`입니다.

- `workflow_id`로 `workflow-appraisal` F1–F6부터 확인합니다. 상담과 평가서를 구별하고 복수 목적은 의뢰인에게 확인한 뒤 독립 의뢰를 분리합니다.
- 보상은 개별 자산 검토 전에 `compensation_workflow_id`로 `workflow-compensation-chain`을 읽습니다.
- 실무자 안내는 `practitioner_id`, 비교표는 `page_id`를 사용합니다. 다음 부분은 같은 `revision`과 `next_offset`으로 요청합니다(페이지 커서는 제공하지 않습니다). 비교 색인 JSON과 부칙 파일 전체는 공개 문서가 아닙니다.
- `kapa_get_skill_relations({"node_id":"use/land/general","types":["same_asset_other_purpose"]})`는 한 홉을 반환합니다. `next_cursor`는 같은 노드·필터 및 두 저장소의 동일 커밋에서만 쓸 수 있으며 10분 후 또는 서버 재시작 시 만료됩니다. `same_asset_other_purpose`는 다른 의뢰의 비교 경로입니다.
- `kapa_read_skill_evidence`에는 페이지에 명시된 `evidence_id`와 비교 페이지의 `revision`을 전달합니다. 원문 범위, 판본, 출처 URL, 부칙 공포 식별자(해당할 때), 파일 해시를 돌려줍니다. `source_revision`은 인용 고정본으로, 요청의 `revision`과 다를 수 있습니다.
- 각 호출은 두 HEAD를 한 번씩 확정한 뒤 Git 객체만 읽습니다. 미커밋 변경은 읽거나 검사하지 않습니다. 검증이나 자원 한도에 실패하면 `status: withheld`와 경고를 반환합니다. 고정 knowledge 커밋의 잠금만 맞지 않으면 두 리비전을 표시하고 skills 단독 탐색만 허용합니다. 후보·참고·과세 관문은 법적 결론이 아닙니다 (`legal_verified=false`).

## 클라이언트 연결

[인증된 loopback HTTP 준비·검증 안내](examples/private-http.md)는 stdio와 별도로
명시적으로 켜는 전송 방법과 아직 검증하지 않은 chat 연결의 설정 조건을 설명한다.
실제 Codex/Claude 설정은 자동으로 변경하지 않는다.

별도 임시 설정으로 실시한 native 확인에서 Claude Code **2.1.319**의 `mcp list`는
인증된 loopback HTTP 서버에 **Connected**를 보고했다. `CLAUDE_CONFIG_DIR`와 사용자
프로필을 격리하고 환경변수 placeholder만 등록했으며, 소유 서버 종료와 임시 파일 정리를
확인했다. Codex **0.167.0**은 격리한 `CODEX_HOME`에서 `mcp add/list` 설정 파싱만
확인했으며 native 네트워크 연결은 시험하지 않았다. 모델 호출과 실제 등록 변경은 없었다.
이는 Claude Code의 MCP health 확인이며 Claude/ChatGPT cloud chat 연결 확인은 아니다.
공식 설정 근거: [Claude MCP 관리·health·환경변수](https://code.claude.com/docs/en/mcp),
[Claude 설정 디렉터리](https://code.claude.com/docs/en/env-vars),
[Codex MCP 설정](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).

## 라이선스

이 저장소의 자체 작성 코드와 문서에는 [AGPL-3.0-only](LICENSE)가 적용됩니다. 수정한 MCP 서버가 네트워크를 통해 사용자와 상호작용하도록 제공하는 경우, AGPL 제13조에 따라 그 사용자 모두에게 수정본의 대응 소스(Corresponding Source)를 네트워크로 무상으로 받을 수 있는 방법을 명확히 안내해야 합니다. 이 의무는 서버의 사설·loopback 전송 정책을 변경하지 않습니다.

## 근거와 선택 조판

`kapa_create_evidence_bundle(task, document_ids, question_ids, as_of)`는 선택된 원문 ID,
해시·revision과 검토·날짜 공백을 고정한다. `document_ids`는 reader가 허용한 보조 material ID도
받는다. `kapa_read_material`로 FAQ·identity-hold·`law/<id>@<sequence>`의 메타데이터를
읽는다. `kapa_read_document`의 `<repo>:<path>` 규칙은 바뀌지 않는다. 보조 catalog만으로
FAQ가 공식 유권해석이 되거나 과거 조문 원문이 확인되는 것은 아니다.
`kapa_get_evidence_bundle`은 입력이 달라졌으면 거부하고, `kapa_validate_evidence_bundle`의
valid/stale/checks는 재현성을 검사한다. `legal_verified=false`와 coverage/gaps를 유지한다.

근거 묶음은 설정된 `KAPA_JOBS_DIR` 아래 `evidence/`의 활성 저장 창에 최대 **128개**를 유지한다. 새 묶음 생성 시
공간이 필요하면 가장 오래된 묶음 디렉터리를 `evidence/archive/<같은 bundle ID>`로 옮기며
불변 파일은 보존한다. 여기서 활성은 저장 위치 구분이며 실행 중이라는 뜻이 아니다.
이전 bundle ID도 `get/validate`로 계속 사용할 수 있다. 활성 경로 다음 단일 archive 경로만
정확한 ID로 확인하고 archive를 열거하지 않으며, 보관된 묶음에도 같은 digest 검사와 현재
원문 재검사를 적용한다. 잠금·경로 검사 실패나 목적지 충돌은 오류로 처리하고 덮어쓰지 않는다.

원하는 순서의 `question_ids`로 `kapa_create_render_plan`을 호출한다. 기본값은
`noanswers=true`, `include_instructions=true`다. 연구 근거가 필요한 결과는
`require_evidence=true`와 `evidence_bundle_id`를 명시한다. bundle에 선택된 문항이 모두
포함되어야 하며 생성 시와 `kapa_start_render_plan(plan_id)` 직전에 다시 검사한다.
요구 조건과 bundle ID는 재시작 뒤에도 plan에 유지된다. 단순 편집·조판은 근거 없이
만들 수 있으나 법적 판단을 검증했다는 뜻이 아니다. `kapa_get_render_plan`으로 고정 순서,
해시·지시문 정책·경고를 확인하고 시작 뒤 기존 job/artifact 도구를 사용한다.

작업·계획 registry는 조회 가능한 job ID와 plan ID를 각각 최대 **128개** 유지한다.
새 항목에 공간이 필요하면 소유 잠금이 풀린 종료·중단 작업과, 실행 중인 소유 잠금 작업이
참조하지 않는 계획 중 메타데이터 파일 수정시각이 가장 오래된 항목부터 각각 퇴출한다.
실행 중인 작업과 그 계획은 보호하며, 퇴출 가능한 항목이 없으면 용량 오류를 반환한다.
퇴출된 ID는 job/plan 조회와 계획 시작에 사용할 수 없다. PDF·작업 파일·계획 파일은
삭제하지 않으므로 이 한도는 디스크 사용량 제한이 아니다. 유지된 완료 작업에는 고정된
계획 사본이 포함된다. 복원한 종료 작업의 검증 결과를 재사용하더라도 요청한 산출물의
SHA-256은 다시 확인하고, 계획 시작 시 원문 해시와 요구된 근거를 재검사한다.
근거 묶음 archive와 달리 퇴출된 job/plan ID의 archive 조회는 제공하지 않는다.
새 도구나 파일 삭제 API는 추가하지 않는다.

## 검토자용 인용표 읽기

`kapa_render_citation_table(bundle_id, format="markdown")`에 **기존 묶음 ID**를 넣는다.
스프레드시트에서 볼 때는 `format="csv"`를 쓴다. 응답의 `table`이 표 본문이다.
파일을 만들지 않으며 `kapa_get_evidence_bundle`과 같은 재현성 검사를 거친다.
원본이 바뀌었거나 고정 출처가 없는 묶음(빈 묶음 포함)은 조회할 수 없다.

예를 들어 기준일이 **2011-11-01**이고 `law/000001@13`만 선택했다면,
판본 목록에 시행일 **2013-01-01**이 있어도 사건에 적용된 것으로 보지 않는다.
다음은 그 자료 행의 예시다(가상 자료).

| 사건 기준일 | 원문명·조항 (자료 ID) | 자료 구분 | 판본·시행일 | 부칙·경과조치 확인 | 검토 상태 | 확인하지 못한 점 |
|---|---|---|---|---|---|---|
| 2011-11-01 | law/000001@13 | 판본 메타데이터 | 목록 판본 13 · 시행일 2013-01-01 | 미확인 | 검토 미확인 | 당시 조문 원문 미확보 · 적용 여부 미확인; 원자료 경고는 묶음에 저장되지 않음 — 원문 확인; 기준일 이후 시행 판본 |

먼저 **묶음 전체** 행의 `legal_verified=false`, 조사 범위와 경고를 읽는다. 자료 행의
`confirmed`는 그 자료에 기록된 참조 상태이지 법적 검증이 아니다. 원문으로 분류된
파일도 사건일의 조문 본문을 대신하지 않는다. FAQ는 공식 유권해석이 아니며,
동일성 미해결 자료는 다른 자료와 합쳐 인용하지 않는다.

## 기존 stdio 등록

[복사·붙여넣기용 등록 안내](docs/install.md#use-with-claude-code)에서 사용할 클라이언트를 선택하세요. 실제 경로는 로컬 설정에만 저장됩니다.
로컬 stdio로 읽은 자료도 클라이언트가 선택한 모델 서비스에 전달될 수 있으므로
자료 공유 범위는 해당 조직 정책을 따른다.

## Codespaces

GitHub 저장소의 **Code → Codespaces**에서 개발 환경을 열면 CI와 같은 Python 3.12 테스트·문서 빌드 의존성이 설치됩니다.
긴 합성 테스트도 Codespace 터미널에서 `python -m uv run --locked --extra test python -I -B -m pytest -p no:cacheprovider`로 시작할 수 있습니다.
Hugging Face(HF)·데이터 API 자격증명과 운영 데이터는 제공되지 않습니다. 서버 포트를 공개하거나 터널을 열지 않습니다.

## 검증

테스트 의존성을 포함하여 설치한 뒤 전체 synthetic suite를 실행한다.
Windows PowerShell 예시:

```powershell
uv sync --locked --extra test --python 3.12
uv run --locked --extra test --python 3.12 python -I -B -m pytest -p no:cacheprovider
```

위 uv 명령은 Linux/macOS에서도 동일하다. 설치 후 가상환경 Python으로 직접 실행하려면
Windows에서는 `.venv/Scripts/python.exe`, Linux/macOS에서는 `.venv/bin/python`을 사용한다.
서버 테스트는 정상 설치된 패키지를 import하며 별도 `PYTHONPATH` 설정은 필요 없다.
작은 임시 fixture와 주입한 서비스로 모든 도구의 인자 전달, annotations,
resources와 prompt를 확인한다. SDK의 legacy 모드는 context 진입 시 실제
`initialize` handshake를 수행한다. 별도 stdio 프로세스에도 초기화 →
`list_tools` → `call_tool`을 수행한다. 이 검증은 실제 데이터·키·모델 API·TeX를
사용하지 않으며 renderer의 PDF 품질이나 데이터 해석 정확성을 대신하지 않는다.

[GitHub Actions CI](.github/workflows/ci.yml)는 Ubuntu와 Windows의 Python 3.12에서
uv 0.11.14와 `uv.lock`으로 같은 설치·pytest 명령을 실행한다. adapter 저장소만 checkout하고
`contents: read`, `persist-credentials: false`를 사용한다. 네 원본 저장소 checkout,
저장소 secrets, 실제 자격증명 파일, 모델·법령 API, TeX 설치가 필요하지 않다.
테스트가 임시 원본 구조와 가짜 build 프로그램을 직접 만든다. 패키지 설치에는
Python 패키지 인덱스 접근이 필요하며, 링크 생성 권한에 따라 일부 테스트가 skip될 수 있다.

0.2.0의 2026-11-10 Windows 통합 시험은 **134 passed, 3 skipped / 121.56초**였다.
실제 stdio 도구 17개를 조회하고 1·2차 각각 두 문항을 역순으로 선택하여 번호를 다시 붙인
PDF를 만들었다(56,006·74,916 bytes, 누락 glyph 0개). 새 서버 프로세스에서도 계획·작업·PDF를
복구하여 조회했다. 첫 페이지와 추출 텍스트에서 순서·번호·한글·여백을 확인했다.
인증된 HTTP의 실제 초기화·도구/문서 읽기와 인증·Host·Origin 거부도 별도 시험했다.

기존 0.1.0의 2026-11-09 Windows 로컬 통합 검증에서 `uv sync --locked --extra test`가 성공했고,
정상 권한의 전체 pytest 실행 결과는 **97 passed, 2 skipped / 48.37초**였다.
실제 stdio에서도 초기화·도구 목록과 10개 도구 전체 흐름이 통과했다.
네 저장소 조회, 1차·2차 문항 원문 읽기, 지식 검색, 관계 조회에서
confirmed issue 17개·verified 17개를 확인하고 조판·산출물 조회까지 검증했다.

기존 `kapa_start_render`의 단일 문항 조판은 upstream `--single` 동작을 사용하므로 `00.tex`
공통 지시문이 포함되지 않는다. 지시문 정책이 필요한 선택 조판은 새 render plan을 사용한다.

Windows 실제 단일 문항 조판 결과 PDF는 46,030 bytes였고 누락 glyph는 0개였다.
PDF 페이지를 이미지로 확인하여 한글·선택지·여백이 정상임을 확인했다.
이 결과는 해당 로컬 환경과 단일 문항에 대한 검증이며, 모든 문항의 시각 품질이나
법적·정답 정확성을 보증하지 않는다. 호스팅된 Ubuntu·Windows CI 결과는 별도로 확인한다.

렌더러는 검토된 신뢰 가능한 checkout과 TeX만 대상으로 한다. 파일·시간·동시 작업
제한과 shell escape 차단은 방어 수단이며 OS/네트워크 격리나 강제 메모리·CPU 제한을
제공하지 않는다. 산출물은 로컬 경로 메타데이터로 제공하고, job registry는 소유
메타데이터 검증 후 재시작 시 복구한다. 실제 데이터 smoke와 실제 조판 검증은 별도로 수행한다.

조회 입력의 하드링크를 거부하고, 관계 검토의 URL·인용문을 해시 확인된 저장 원문과
대조한다. Git 무시 대상의 허용 문서도 clean HEAD 근거로 표시하지 않는다. 탐색 예산은
파일과 디렉터리 모두에 적용한다. 조판은 부모 종료 뒤에도 소유 process group/Windows
Job Object를 정리하며, 전체 compiler log를 순차 검사한다. 준비 실패도 소유 작업 기록과
작업 수 한도에 포함한다. 이 방어 수단을 호스트 OS 격리로 해석하지 않는다.

HEAD 출처 확인은 상태 표시만 사용하지 않는다. 요청마다 Git HEAD manifest와 실제 파일의
raw Git blob 해시를 대조하므로 `assume-unchanged`나 수정된 lock도 clean/resolved로
잘못 표시하지 않는다. Git 출력은 읽는 동안 크기와 시간을 제한한다. 1차 정답 조회는
해당 과목의 40행 블록을 벗어나지 않으며, JSON의 비유한 수치는 거부한다.

읽기·HEAD 대조·탐색에는 요청 전체 64MiB·60초·12만 항목 예산도 적용하며 초과 시
전용 오류로 중단한다. 관계 ID가 중복된 ledger는 검토 이력을 붙이기 전에 거부한다.
조판의 복사 입력과 생성 출력은 별도 예산이다. 기록된 복사본이 그대로일 때만 출력
계산에서 제외하고, 변경된 복사본은 거부하며 예상 밖 생성 파일·디렉터리도 계산한다.

Windows XeTeX의 PDF backend 실행에 필요한 `COMSPEC`은 호출자가 제공한 값을
상속하지 않고 `SystemRoot/System32/cmd.exe`로 구성한다. 신뢰 경계에는 실행 환경의
`SystemRoot`, Windows 시스템 실행 파일, 설치된 TeX 도구와 backend도 포함된다.
`-no-shell-escape`, `shell_escape=f`, `openout_any=p`는 유지하지만 PDF backend의
프로세스 실행 자체를 없애지는 않는다. 원본 wrapper의 상위 디렉터리 import를 위해
입력 정책은 `openin_any=r`이며 호스트 파일 읽기를 격리하지 않는다.
신뢰하지 않는 checkout·TeX를 처리하려면 별도 OS/네트워크 격리가 필요하다.

공식 참고: [Python SDK](https://github.com/modelcontextprotocol/python-sdk),
[v2 마이그레이션](https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/migration.md),
[uv GitHub Actions 연동](https://docs.astral.sh/uv/guides/integration/github/).

## Python 코드 검사

Git과 uv가 설치된 저장소 루트에서 Bash 또는 Git Bash로 `bash tools/check_ruff.sh`를 실행합니다. 기존 CI의 Ubuntu 테스트와 같은 Ruff 0.14.10으로 lint와 포맷을 검사합니다. 두 검사 모두 `--isolated --target-version py312`를 사용합니다.

`git ls-files`로 변경 여부와 무관하게 추적 중인 모든 `.py`와 `.pyi`를 찾습니다. 새 파일은 먼저 Git에 추가하세요. 현재 별도 생성물이나 동결판 Python 파일은 없습니다. [배포 절차](docs/RELEASING.md)에 따라 허브 원문과 SHA-256이 일치해야 하는 `tools/vendor/marketplace_v2.py`만 제외합니다. 생성기와 테스트도 검사합니다.

### v7-108-88 통합 스냅샷 실행

`kapa-mcp`와 `python -m kapa_mcp`는 기본적으로 분리 저장소를 사용한다.
`KAPA_INTEGRATED_SNAPSHOT` 미설정 또는 `0`은 분리, `1`만 통합이다.
stdio와 streamable-http 모두 동일하다. 기존 KAPA_LAYOUT과 HTTP 인증 설정은 유지한다.
시험과 함께 사용할 때는 `KAPA_INTEGRATED_SNAPSHOT=1`로 설정하고
`KAPA_WORKSPACE`에 두 저장소의 공통 디렉터리인 `workspace`의 절대 경로를 지정한다.
`KAPA_JOBS_DIR`은 workspace 밖의 별도 절대 경로로 지정한다.

- `workspace/kapa_reference`는 고정 통합 Git 루트(12815913)이며
  SOURCES.json, kapa_skills, kapa_knowledge와 두 원본의 Git 이력이 필요하다.
- `workspace/kapa_exam`은 별도 Git 저장소이며 first와 second를 그대로 사용한다.
  시험 저장소를 통합 Git 루트 안에 넣으면 미추적 파일 검사에서 거부될 수 있다.

통합 모드에서만 직계 항목 `kapa_reference`가 있으면 그 경로를 검증한다.
링크와 잘못된 판본은 거부하며 다른 경로로 재시도하지 않는다.
해당 항목이 없으면 기존처럼 KAPA_WORKSPACE 자체를 통합 루트로 검증한다.
상위 디렉터리에서 시험 저장소를 찾지 않는다.
실제 조회 회귀 검사는 위 형제 배치의 절대 경로를 `KAPA_TEST_SIBLING_WORKSPACE`에
설정한 뒤 `python -m pytest tests/test_snapshot_mode.py`로 실행한다.

잘못된 값, 판본 불일치, 변경된 원본은 시작 시 종료 코드 2로
거부한다. 분리로 복귀하려면 변수를 해제하고 기존 분리 작업 경로로 재시작한다.

통합 모드에서는 비교·페이지·관계·근거 요청마다 두 원본을 다시 검증한다. 통합 Git 루트에서 각 원본 커밋의 이력과 파일을 읽으며 응답 판본도 원본 커밋이다. 기존 색인 승인 조건을 충족하지 못한 토지 비교는 계속 보류한다.
