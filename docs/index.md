---
title: "감정평가 자료 검색을 위한 로컬 MCP 시작하기"
description: "감정평가사 기출문제와 저장된 실무 자료를 로컬 AI 클라이언트에서 검색하는 KAPA MCP의 사용 범위와 설치 준비 과정을 안내합니다."
---
<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# KAPA MCP란? { #local-kapa-mcp }

> **비공식 프로젝트입니다.** 한국산업인력공단(Q-Net), 국토교통부, 한국감정평가사협회와 무관하며, 이들 기관의 승인·후원을 받지 않았습니다. 공식 정답·법령 해석·감정평가 결과를 보증하지 않으니 중요한 판단은 원문과 공식 자료로 확인하세요.
>
> *Unofficial project — not affiliated with or endorsed by HRDK (Q-Net), the Ministry of Land, Infrastructure and Transport (MOLIT), or the Korea Association of Property Appraisers.*

감정평가사 기출문제와 저장된 감정평가 실무 자료를 내 AI 클라이언트에서 검색하고 원문을 읽는 로컬 도구입니다. 시험 준비나 실무 자료 조사에 쓸 수 있습니다. 이 사이트는 **설치와 문제 해결**만 다룹니다. 수험생·실무자·개발자별 시작 경로와 공지는 [kapanet-dev 허브](https://kapanet.dev/)에서 고르세요.

## 설치 시작하기

<nav class="kapa-start" aria-label="설치 단계 바로가기" markdown="1">

- [Windows 준비](install.md#windows-powershell)
- [macOS · Linux 준비](install.md#macos-linux)
- [PyPI 설치](install.md#pypi-install)
- [설치 확인](maintenance.md#verify-installation)
- [업데이트](maintenance.md#update)
- [문제 해결](maintenance.md#troubleshooting)

</nav>

1. **준비:** [Windows PowerShell](install.md#windows-powershell) 또는 [macOS / Linux bash·zsh](install.md#macos-linux) 블록을 붙여 넣으세요. uv, Git, Python을 확인하고 홈 아래 경로를 지정합니다.
2. **설치:** 같은 터미널에서 [PyPI 설치 블록](install.md#pypi-install)을 붙여 넣으세요. 공개 원본 저장소 세 곳(`kapa_exam`, `kapa_skills`, `kapa_knowledge`)을 복제합니다.
3. **연결:** [Claude Code](install.md#use-with-claude-code), [Codex](install.md#use-with-codex), [Claude Desktop JSON](install.md#claude-desktop-local-stdio)은 `uvx --python 3.12 kapa-mcp==0.3.2`를 사용합니다. Windows의 Desktop은 릴리스에 번들이 있으면 대신 [MCPB](install.md#mcpb-pilot-windows)를 선택할 수 있습니다.
4. **확인:** [서버 버전, 도구 22개와 실제 기출문항 1개](maintenance.md#verify-installation)를 확인하세요.
5. **제거:** 사용을 마치면 [등록만 제거](maintenance.md#uninstall)할 수 있습니다.

## 사용 범위와 주의 사항 { #safety-boundaries }

- 이 설치 안내와 MCPB 번들은 **로컬 stdio 전용**입니다. 소스 설치에서 별도로 설정할 수 있는 HTTP도 인증된 `127.0.0.1` 연결만 허용합니다. 공개 엔드포인트, 프록시, 터널은 지원하지 않습니다.
- MCPB는 **서명되지 않았고**, 첫 실행에는 Python 및 의존성 다운로드를 위한 네트워크 연결이 필요할 수 있습니다. 실제 호스트 앱에서의 설치·업데이트·제거는 **미시험**입니다. 프로토콜 및 문항 조회 검증과 구분하세요.
- 서버는 원본 저장소를 읽기만 합니다. 자료 수집·갱신, 법령·모델 API 호출, 클라이언트 설정 수정은 하지 않습니다. 다만 클라이언트는 읽은 자료를 모델 서비스로 보낼 수 있으므로 공유 정책을 확인하세요. 저장소 공개 여부는 접근 권한의 근거가 아닙니다.
- 설치 도구는 전용 작업공간에 스냅샷을 만들며, 직접 요청할 때만 변경 사항이 없는 설치 관리 스냅샷을 업데이트합니다. 실무 작업공간은 지정하지 마세요. 업데이트 전 서버와 파일을 쓰는 다른 프로세스를 중지하세요.
- 릴리스는 [PyPI](https://pypi.org/project/kapa-mcp/) 및 [MCP Registry](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.kapanet-dev/kapa-mcp)에 등록되어 있습니다. Registry 등록은 공개 서버를 제공한다는 뜻이 아닙니다.
- 조판 결과는 격리된 작업 디렉터리에만 씁니다. 신뢰할 수 있는 TeX와 원본만 사용하세요. 파일·시간 제한과 셸 실행 차단은 운영체제 샌드박스가 아닙니다.

**법적 정확성이나 공식 정답을 보증하지 않습니다.** 검색 결과, 고정 커밋, 재현 가능한 근거도 과거 법령의 전체 수록 여부나 2차 시험의 공식 정답을 보장하지 않습니다. 경고와 `legal_verified=false`를 그대로 확인하세요.

## 준비물 { #prerequisites }

uv, Git, Python 3.12와 사용할 MCP 클라이언트가 필요합니다. [운영체제별 준비 블록](install.md#choose-a-reviewed-revision)이 필요한 도구를 설치하거나 확인합니다. GitHub 및 Python 패키지 인덱스에 접속할 수 있어야 하지만 API 키나 Git 토큰은 필요하지 않습니다.

복제한 원본 세 곳은 `KAPA_WORKSPACE`(홈 아래 `kapa-workspace-exam`), 조판 결과는 `KAPA_JOBS_DIR`(홈 아래 `kapa-jobs`)에 둡니다. 두 환경 변수 모두 필요합니다. 원본 디렉터리는 출력에 사용하지 않습니다. 심볼릭 링크나 Windows 정션을 포함하지 않는 로컬 홈을 사용하세요.

PDF 조판에만 XeLaTeX, 원본이 요구하는 TeX 패키지와 한글 글꼴이 필요합니다. 검색과 조회에는 TeX가 필요하지 않습니다.

## 토지 비교 파일럿 (미출시) { #land-comparison-pilot }

개발 소스의 `kapa_get_comparisons`는 기존 `kapa_route_task`와 별개로 토지 비교 후보와 skills·knowledge 커밋을 반환합니다. 목적과 기준을 확인한 후 `kapa_read_skill_page`에 페이지 ID와 skills 리비전을 전달하세요. 이 도구들은 Git 커밋 객체만 읽고 미커밋 변경은 무시합니다. `kapa_get_skill_relations`는 skills 관계, `kapa_read_skill_evidence`는 색인에 등록된 원문 범위만 조회합니다. 검증에 실패하면 기존 4개 입구로 돌아갑니다. 법적 판단·현행성 보증이 아니며 이전 릴리스(0.2.x) 설치에는 포함되지 않습니다. [도구 사용법과 경계](https://github.com/kapanet-dev/kapa_mcp#토지-비교-파일럿-미출시)를 참고하세요.

## 거래 조회 MCP `kapa-data`는 선택이며 별도입니다 { #market-data-coming-later }

기본은 이 안내의 로컬 `kapa` 하나입니다. [`kapa_runtime`](https://github.com/kapanet-dev/kapa_runtime#로컬-데이터-조회-mcp)의 `kapa-data`는 이 안내로 함께 설치되거나 활성화되지 않으며, 쓰려면 같은 클라이언트에 **별도 로컬 stdio 서버로 따로 등록**합니다. 검증된 로컬 ACTIVE 스냅샷이 필요하고 외부 사용자에게 스냅샷을 제공하는 일은 아직 예정 단계입니다.

- `kapa`는 `kapa-data` 없이 그대로 동작합니다. 두 서버는 서로 호출하지 않고 자격증명을 공유하지 않으며, 거래 조회 결과는 근거 묶음에 자동으로 편입되지 않습니다.
- 공개 저장소 HEAD나 네트워크로 대체 조회하지 않으며 공개 endpoint·터널도 없습니다.
- 아파트 거래 자료는 전국 시군구별 수집을 목표로 서울부터 수집을 시작했습니다. 실제 조회 범위는 검증된 로컬 ACTIVE 스냅샷에 수록된 시군구와 계약월로 한정됩니다. 조회 전에 `get_data_coverage`로 대상 지역과 기간을 확인하세요.
- 정상적인 조회 0건(`no_data`)과 ACTIVE 스냅샷 부재(`no_active_release`)·손상 또는 미검증(`active_snapshot_unverified` 오류)은 다릅니다. 진단은 [kapa_runtime RUNBOOK](https://github.com/kapanet-dev/kapa_runtime/blob/main/docs/RUNBOOK.md#로컬-조회-mcp-stdio)을 따르세요.

## 공시가격 집계 대조

[시도별 공시가격 집계 대조](compare-price.md)에서 검증된 로컬 집계와 허브 또는 Skills 결과를 한 시도씩 비교하는 방법을 확인하세요.

## English summary

KAPA MCP reads saved Korean appraisal exam questions and research sources over local stdio. Follow the [copy-and-paste installation guide](install.md) for the PyPI command `uvx --python 3.12 kapa-mcp==0.3.2`, which clones three public source repositories (`kapa_exam`, `kapa_skills`, `kapa_knowledge`). Both `KAPA_WORKSPACE` and `KAPA_JOBS_DIR` are required. Then [verify the server version, list 22 tools and read a real question](maintenance.md#verify-installation). To stop using it, [remove the client registration](maintenance.md#uninstall). The optional [Windows bundle](install.md#mcpb-pilot-windows) is unsigned; installation, update and removal in the Desktop app remain untested.
