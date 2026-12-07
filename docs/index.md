<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# KAPA MCP란? { #local-kapa-mcp }

감정평가사 기출문제와 저장된 감정평가 실무 자료를 내 AI 클라이언트에서 검색하고 원문을 읽는 로컬 도구입니다. 시험 준비나 실무 자료 조사에 쓸 수 있습니다.

**1. 내 클라이언트에 설치** — 기본 안내는 사전 릴리스 [`v0.2.0-rc.2`](install.md#choose-a-reviewed-revision) 기준입니다.

- **Claude Desktop:** [Windows MCPB 설치](install.md#mcpb-pilot-windows) · [수동 설정](install.md#claude-desktop-local-stdio)
- **Claude Code:** [Windows PowerShell](install.md#windows-powershell) · [macOS / Linux](install.md#macos-linux)
- **Codex:** [CLI 등록 및 TOML 설정](install.md#use-with-codex)

**2. 성공 확인** — [도구 18개가 연결되는지 확인하고 실제 기출문항 1개를 읽어보세요](maintenance.md#verify-installation).

**3. 제거** — 더 이상 필요 없다면 [클라이언트에서 등록을 제거하세요](maintenance.md#uninstall). 작업 파일은 자동으로 삭제되지 않습니다.

## 사용 범위와 주의 사항 { #safety-boundaries }

- 이 설치 안내와 MCPB 번들은 **로컬 stdio 전용**입니다. 소스 설치에서 별도로 설정할 수 있는 HTTP도 인증된 `127.0.0.1` 연결만 허용합니다. 공개 엔드포인트, 프록시, 터널은 지원하지 않습니다.
- MCPB는 **서명되지 않았고**, 첫 실행에는 Python 및 의존성 다운로드를 위한 네트워크 연결이 필요할 수 있습니다. 실제 호스트 앱에서의 설치·업데이트·제거는 **미시험**입니다. 프로토콜 및 문항 조회 검증과 구분하세요.
- 서버는 원본 저장소를 읽기만 합니다. 자료 수집·갱신, 법령·모델 API 호출, 클라이언트 설정 수정은 하지 않습니다. 다만 클라이언트는 읽은 자료를 모델 서비스로 보낼 수 있으므로 공유 정책을 확인하세요. 저장소 공개 여부는 접근 권한의 근거가 아닙니다.
- 설치 도구는 전용 작업공간에 스냅샷을 만들며, 직접 요청할 때만 변경 사항이 없는 설치 관리 스냅샷을 업데이트합니다. 실무 작업공간은 지정하지 마세요. 업데이트 전 서버와 파일을 쓰는 다른 프로세스를 중지하세요.
- [PyPI 설치](install.md#pypi-install)는 PyPI 게시 후 사용 가능합니다. 그전에는 검토된 Git 소스 또는 릴리스 번들을 사용하세요.
- 조판 결과는 격리된 작업 디렉터리에만 씁니다. 신뢰할 수 있는 TeX와 원본만 사용하세요. 파일·시간 제한과 셸 실행 차단은 운영체제 샌드박스가 아닙니다.

**법적 정확성이나 공식 정답을 보증하지 않습니다.** 검색 결과, 고정 커밋, 재현 가능한 근거도 과거 법령의 전체 수록 여부나 2차 시험의 공식 정답을 보장하지 않습니다. 경고와 `legal_verified=false`를 그대로 확인하세요.

## 준비물 { #prerequisites }

[uv](https://docs.astral.sh/uv/getting-started/installation/), [Git](https://git-scm.com/downloads), 사용할 MCP 클라이언트가 필요합니다. `uv --version`, `git --version`으로 확인하세요. Python 3.12 이상이 필요하며 uv로 설치할 수 있습니다. GitHub와 Python 패키지 인덱스에 접속할 수 있어야 하지만 공개 저장소 설치에는 API 키나 Git 토큰이 필요하지 않습니다.

`KAPA_WORKSPACE` 아래에는 `kapa_edu_1`, `kapa_edu_2`, `kapa_skills`, `kapa_knowledge`가 나란히 있어야 합니다. 출력에는 별도 하위 디렉터리 `_kapa_jobs`를 사용합니다. 원본 저장소나 작업공간 루트 자체를 출력 경로로 지정하지 마세요. 절대 경로를 쓰고 심볼릭 링크·재분석 지점이 포함된 경로는 피하세요.

PDF 조판에만 XeLaTeX, 원본이 요구하는 TeX 패키지와 한글 글꼴이 필요합니다. 검색과 조회에는 TeX가 필요하지 않습니다.

## 시장자료 MCP는 별도입니다 { #market-data-coming-later }

`kapanet-dev/kapa_runtime`의 시장자료 MCP인 `kapa-data`는 외부 사용자에게 아직 제공되지 않습니다. 이 안내로는 함께 설치되거나 활성화되지 않습니다.

## English summary

KAPA MCP reads saved Korean appraisal exam questions and research sources over local stdio. Use the [rc.2 installation guide](install.md), then [check for 18 tools, read a real question, and find removal instructions](maintenance.md). The Windows MCPB is unsigned; native host installation, update and removal remain untested.
