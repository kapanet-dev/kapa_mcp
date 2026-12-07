<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 설치 및 연결 { #install-and-connect }

[준비물](index.md#prerequisites)을 확인하고 클라이언트를 선택하세요. **Claude Desktop**은 [Windows MCPB](#mcpb-pilot-windows) 또는 [수동 설정](#claude-desktop-local-stdio), **Claude Code**는 [Windows](#windows-powershell) 또는 [macOS / Linux](#macos-linux), **Codex**는 [CLI 등록 또는 TOML](#use-with-codex)을 사용합니다. 연결 후에는 [도구 18개와 실제 문항 읽기](maintenance.md#verify-installation)를 확인하세요.

## 버전 선택: 기본은 v0.2.0-rc.2 { #choose-a-reviewed-revision }

[Windows MCPB 기본 경로](#mcpb-pilot-windows)는 `v0.2.0-rc.2` 사전 릴리스입니다. 아래 소스 설치 명령도 같은 전체 커밋 SHA를 사용합니다. 설치 도구와 클라이언트에서 같은 커밋을 쓰고, 재현 가능한 설치에는 `main`을 쓰지 마세요. `v0.2.0-rc.1`은 [보관 경로](#mcpb-archive-rc1)에서만 안내합니다. 번들 파일명은 같지만 해시는 다릅니다.

Git에서 실행하는 `uvx --from <패키지 참조> kapa-mcp`는 콘솔 진입점을 실행하지만 전이 의존성에 저장소의 `uv.lock`을 적용하지 않습니다. 잠금 파일 그대로 설치하려면 해당 커밋을 체크아웃하여 `uv sync --locked --python 3.12`를 실행하고 설치된 `kapa-mcp` 실행 파일을 사용하세요. SDK 직접 의존성은 `mcp==2.3.0`입니다.

## PyPI 설치: `uvx kapa-mcp` (PyPI 게시 후 사용 가능) { #pypi-install }

게시 전에는 [검토된 Git 설치](#choose-a-reviewed-revision)를 사용하세요. 게시 후에는
Python 3.12 이상과 `uv`를 설치하고 다음 명령으로 서버를 실행할 수 있습니다.

```sh
uvx kapa-mcp
```

실행 전 작업공간을 준비하세요. 검토된 원본 스냅샷이 없다면, 게시 후
`uvx --from kapa-mcp kapa-mcp-setup --workspace <ABSOLUTE_NEW_WORKSPACE>`로
새 전용 작업공간을 만들고 도구가 출력한 절대 경로를 사용하세요. 기존 작업공간을
재사용할 때는 서버의 패키지 버전과 검토된 원본 핀이 일치하는지 확인하세요.
`uvx kapa-mcp`는 클라이언트가 실행하는 stdio 명령입니다. 재현 가능한 설치에는
서버와 설치 도구 양쪽에 같은 `kapa-mcp==X.Y.Z` 버전을 고정하세요. RC만 게시됐다면
`kapa-mcp==X.Y.ZrcN`처럼 해당 버전을 명시하세요.

**Claude Code:** 경로 자리표시자를 실제 절대 경로로 바꾸고 사용할 프로젝트에서 실행하세요.

```sh
claude mcp add --scope local --transport stdio --env "KAPA_WORKSPACE=<ABSOLUTE_WORKSPACE>" --env "KAPA_JOBS_DIR=<ABSOLUTE_JOBS_DIR>" --env KAPA_TRANSPORT=stdio kapa -- uvx kapa-mcp
```

**Codex:** `~/.codex/config.toml`의 해당 서버 항목을 설정하세요. `uvx`가 PATH에
없으면 실행 파일의 절대 경로를 사용하세요.

```toml
[mcp_servers.kapa]
command = "uvx"
args = ["kapa-mcp"]

[mcp_servers.kapa.env]
KAPA_WORKSPACE = "<ABSOLUTE_WORKSPACE>"
KAPA_JOBS_DIR = "<ABSOLUTE_JOBS_DIR>"
KAPA_TRANSPORT = "stdio"
```

등록 후 [연결과 문항 조회](maintenance.md#verify-installation)를 확인하세요.

## Claude Desktop: Windows MCPB 설치 (v0.2.0-rc.2) { #mcpb-pilot-windows }

- **버전·다운로드:** [v0.2.0-rc.2 사전 릴리스](https://github.com/kapanet-dev/kapa_mcp/releases/tag/v0.2.0-rc.2)에서 `kapa-mcp-0.2.0.mcpb`와 `.sha256`을 받으세요. `server.json`은 배포 메타데이터이며 Registry 등록은 아직 없습니다.
- **소스 커밋:** `1c3ad0ec5d8152b7955eef519de353682becf361`
- **번들 SHA-256:** `a5bc18cf708f322949fb1587b51c29084e59facaf65a80eb6b7bb4557b27b377`

PowerShell에서 로컬 디스크의 새 전용 작업공간을 준비하고 번들을 열기 전에 해시를 확인하세요. `$HOME`이 리디렉션 또는 링크된 경우 `$workspace`를 로컬 디스크의 새 절대 경로로 바꾸세요. `$bundle`은 받은 파일의 경로로 바꾸세요.

```powershell
$ref = '1c3ad0ec5d8152b7955eef519de353682becf361'
$workspace = Join-Path $HOME 'kapa-workspace'
$jobs = Join-Path $workspace '_kapa_jobs'
$bundle = 'C:\path\to\kapa-mcp-0.2.0.mcpb'
$expected = 'a5bc18cf708f322949fb1587b51c29084e59facaf65a80eb6b7bb4557b27b377'
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $bundle -ErrorAction Stop).Hash -ne $expected) { throw 'SHA-256 mismatch; do not open the bundle' }
uvx --from "git+https://github.com/kapanet-dev/kapa_mcp@$ref" kapa-mcp-setup --workspace $workspace
if ($LASTEXITCODE -ne 0) { throw 'Setup failed; do not install the extension' }
```

성공하면 `# Snapshots installed.`로 시작하는 완료 문구와 환경 변수 설정 예가 표시됩니다. 이어서 [확장 열기 및 설정](#mcpb-desktop-settings)을 진행하세요. rc.2는 오프라인 프로토콜 시작(`initialize`, `tools/list` 18개)과 실제 문항 조회를 확인했으며, 실제 호스트 설치·업데이트·제거는 **미시험**입니다.

## 보관: Claude Desktop Windows MCPB (v0.2.0-rc.1) { #mcpb-archive-rc1 }

기존 rc.1 재현용입니다. 신규 설치에는 [rc.2](#mcpb-pilot-windows)를 사용하세요. rc.2와 파일명이 같아도 아래 SHA-256을 일치시켜야 합니다.

- **버전·다운로드:** [v0.2.0-rc.1 사전 릴리스](https://github.com/kapanet-dev/kapa_mcp/releases/tag/v0.2.0-rc.1)의 `kapa-mcp-0.2.0.mcpb`와 `.sha256`
- **소스 커밋:** `b482319bb02fd1d92879e1f8f83963ec160cba02`
- **번들 SHA-256:** `a4e39b801fc1dea564a6e119ea590bfc130bb5fd075c92fb79e34f277c1e179d`

rc.1 파일을 받은 뒤 아래 `$bundle`을 실제 경로로, 필요하면 `$workspace`를 링크나 리디렉션이 없는 로컬 디스크의 새 절대 경로로 바꾸세요.

```powershell
$ref = 'b482319bb02fd1d92879e1f8f83963ec160cba02'
$workspace = Join-Path $HOME 'kapa-workspace-rc1'
$jobs = Join-Path $workspace '_kapa_jobs'
$bundle = 'C:\path\to\kapa-mcp-0.2.0.mcpb'
$expected = 'a4e39b801fc1dea564a6e119ea590bfc130bb5fd075c92fb79e34f277c1e179d'
if ((Get-FileHash -Algorithm SHA256 -LiteralPath $bundle -ErrorAction Stop).Hash -ne $expected) { throw 'SHA-256 mismatch; do not open the bundle' }
uvx --from "git+https://github.com/kapanet-dev/kapa_mcp@$ref" kapa-mcp-setup --workspace $workspace
if ($LASTEXITCODE -ne 0) { throw 'Setup failed; do not install the extension' }
```

완료 문구 `# Snapshots installed.`를 확인한 뒤 [확장 열기 및 설정](#mcpb-desktop-settings)을 진행하세요. rc.1 공개 릴리스가 기록한 검증 범위는 오프라인 시작(`initialize`, `tools/list` 18개)입니다.

### 확장 열기 및 설정 (두 버전 공통) { #mcpb-desktop-settings }

1. 해시가 일치한 `.mcpb`를 Claude Desktop에서 열거나 **설정 → 확장 프로그램(Settings → Extensions)**에 끌어다 놓으세요. 해시는 무결성만 확인하며, 서명되지 않은 번들의 게시자 신원을 보증하지 않습니다.
2. 확장 설정의 `KAPA_WORKSPACE`에는 위 `$workspace`의 실제 절대 경로(네 원본 저장소의 부모)를, `KAPA_JOBS_DIR`에는 `$jobs`의 실제 절대 경로(원본 저장소와 압축을 푼 번들 외부)를 입력하세요. 경로 선택기가 기존 폴더만 받으면 빈 출력 폴더를 먼저 만드세요.
3. [연결을 확인](maintenance.md#verify-installation)하세요. 빈 작업공간으로도 `initialize`와 `tools/list`는 확인할 수 있지만 원본 조회·조판에는 위에서 준비한 스냅샷이 필요합니다.

MCPB 0.4와 `uv` 런타임을 지원하고, 매니페스트의 `uv run --locked --no-build` 인수를 적용하는 클라이언트가 필요합니다. 번들은 Python·휠·원본 저장소·자격증명을 담지 않으며 로컬 stdio로만 실행합니다. 첫 실행 시 PyPI와, Python 3.12가 없다면 클라이언트의 Python 설치 출처에 연결해야 할 수 있습니다. 잠금 파일의 런타임 휠만 설치하고 번들 소스를 빌드 없이 실행합니다. 필요한 휠이 없으면 소스 배포판을 빌드하지 않고 실패합니다. 토큰은 필요하지 않으며 번들 자체가 원본을 복제하거나 클라이언트 설정을 수정하지 않습니다.

## Windows PowerShell { #windows-powershell }

일반 PowerShell에서 실행하세요. 홈 폴더가 리디렉션 또는 링크된 경우 `$workspace`를 로컬 디스크의 새 전용 절대 경로로 바꾸세요.

```powershell
$ref = '1c3ad0ec5d8152b7955eef519de353682becf361'
$package = "git+https://github.com/kapanet-dev/kapa_mcp@$ref"
$workspace = Join-Path $HOME 'kapa-workspace'
$jobs = Join-Path $workspace '_kapa_jobs'
uvx --from $package kapa-mcp-setup --workspace $workspace
if ($LASTEXITCODE -ne 0) { throw 'Setup failed; do not register the server' }
$env:KAPA_WORKSPACE = $workspace
$env:KAPA_JOBS_DIR = $jobs
$env:KAPA_TRANSPORT = 'stdio'
```

`# Snapshots installed.`로 시작하는 문구가 나오면 사용할 클라이언트의 줄을 실행하세요. 두 클라이언트 모두 사용할 경우 두 줄을 각각 실행하세요.

```powershell
claude mcp add --scope local --transport stdio --env "KAPA_WORKSPACE=$workspace" --env "KAPA_JOBS_DIR=$jobs" --env KAPA_TRANSPORT=stdio kapa -- uvx --from $package kapa-mcp
codex mcp add kapa --env "KAPA_WORKSPACE=$workspace" --env "KAPA_JOBS_DIR=$jobs" --env KAPA_TRANSPORT=stdio -- uvx --from $package kapa-mcp
```

## macOS / Linux { #macos-linux }

```sh
ref='1c3ad0ec5d8152b7955eef519de353682becf361'
package="git+https://github.com/kapanet-dev/kapa_mcp@$ref"
workspace="$HOME/kapa-workspace"
jobs="$workspace/_kapa_jobs"
uvx --from "$package" kapa-mcp-setup --workspace "$workspace" || exit 1
export KAPA_WORKSPACE="$workspace"
export KAPA_JOBS_DIR="$jobs"
export KAPA_TRANSPORT=stdio
```

`# Snapshots installed.`로 시작하는 문구가 나오면 사용할 클라이언트의 줄을 실행하세요.

```sh
claude mcp add --scope local --transport stdio --env "KAPA_WORKSPACE=$workspace" --env "KAPA_JOBS_DIR=$jobs" --env KAPA_TRANSPORT=stdio kapa -- uvx --from "$package" kapa-mcp
codex mcp add kapa --env "KAPA_WORKSPACE=$workspace" --env "KAPA_JOBS_DIR=$jobs" --env KAPA_TRANSPORT=stdio -- uvx --from "$package" kapa-mcp
```

Claude Code의 `--scope local`은 현재 프로젝트에 적용됩니다. 사용할 프로젝트에서 등록 명령을 실행하세요. 설치 도구는 원본 저장소 네 곳을 복제하여 전체 커밋 SHA로 detached HEAD를 고정하고 각 HEAD를 확인합니다. 일치하지 않는 기존 디렉터리는 초기화하거나 정리하지 않고 거부합니다. 클라이언트 등록도 자동으로 하지 않습니다.

### 기존 조직 주소에서 이전 { #organization-migration }

`pacappkor` GitHub 주소를 쓰던 설치라면 이전을 지원하는 검토된 커밋에서 [같은 작업공간에 `--update`](maintenance.md#update)를 실행하세요. 설치 관리 스냅샷이 깨끗한 detached HEAD이고 새 핀과 일치하며 마커에 그 저장소의 정확한 옛 HTTPS URL(`.git` 유무 무관)이 기록된 경우에만 origin과 마커를 이전합니다. origin은 해당 옛 URL이거나 이미 현재 `kapanet-dev` 주소여야 합니다. 거부되면 기존 작업공간을 보존하고 새 작업공간을 사용하세요. 마커에 옛 `kapanet` 주소가 남은 경우에도 새 작업공간을 사용하세요.

## Claude Desktop: 수동 stdio 설정 { #claude-desktop-local-stdio }

위 [Windows](#windows-powershell) 또는 [macOS / Linux](#macos-linux) 작업공간 준비 명령만 실행하고 CLI 등록은 건너뛰세요. **설정 → 개발자 → 설정 편집(Settings → Developer → Edit Config)**에서 다음 항목을 `mcpServers`에 병합하세요. 기존 서버 설정은 유지하세요. 일반적인 파일 위치는 Windows에서 `%APPDATA%\Claude\claude_desktop_config.json`, macOS에서 `~/Library/Application Support/Claude/claude_desktop_config.json`입니다. Linux에서는 클라이언트의 Desktop 지원 여부를 확인하세요. 클라우드 원격 커넥터 설정이 아닙니다.

PowerShell의 `Get-Command uvx` 또는 macOS/Linux의 `command -v uvx`로 절대 경로를 찾아 입력하세요. 터미널의 PATH가 GUI에 전달되지 않을 수 있습니다. JSON은 `$HOME`이나 `~`를 확장하지 않습니다. Windows 경로에는 `/`를 쓰거나 백슬래시를 `\\`로 이스케이프하세요.

```json
{
  "mcpServers": {
    "kapa": {
      "command": "ABSOLUTE_PATH_TO_UVX",
      "args": ["--from", "git+https://github.com/kapanet-dev/kapa_mcp@1c3ad0ec5d8152b7955eef519de353682becf361", "kapa-mcp"],
      "env": {
        "KAPA_WORKSPACE": "ABSOLUTE_WORKSPACE_DIRECTORY",
        "KAPA_JOBS_DIR": "ABSOLUTE_WORKSPACE_DIRECTORY/_kapa_jobs",
        "KAPA_TRANSPORT": "stdio"
      }
    }
  }
}
```

저장한 뒤 Desktop을 완전히 종료하고 다시 시작하세요. 토큰이나 모델 API 키는 입력하지 않습니다.

## Codex 연결 { #use-with-codex }

`.mcpb`는 Claude Desktop에서 사용하며 Codex에 설치하지 않습니다. [Windows](#windows-powershell) 또는 [macOS / Linux](#macos-linux) 명령으로 rc.2 작업공간을 준비하고 `codex mcp add` 줄을 실행하세요. 수동 설정을 원하면 등록 명령 대신 아래 TOML을 사용하세요.

## Codex: TOML로 수동 설정 { #codex-toml-alternative }

`~/.codex/config.toml`(또는 따로 설정한 `CODEX_HOME/config.toml`)에 병합하세요. `kapa` 항목을 중복하지 말고 실제 절대 경로로 바꾸세요. TOML의 작은따옴표 문자열은 Windows 백슬래시를 그대로 사용할 수 있습니다. 셸 변수나 `~`는 확장되지 않습니다.

```toml
[mcp_servers.kapa]
command = 'ABSOLUTE_PATH_TO_UVX'
args = ['--from', 'git+https://github.com/kapanet-dev/kapa_mcp@1c3ad0ec5d8152b7955eef519de353682becf361', 'kapa-mcp']

[mcp_servers.kapa.env]
KAPA_WORKSPACE = 'ABSOLUTE_WORKSPACE_DIRECTORY'
KAPA_JOBS_DIR = 'ABSOLUTE_WORKSPACE_DIRECTORY/_kapa_jobs'
KAPA_TRANSPORT = 'stdio'
```

## 명령 출처 및 번들 빌드 { #command-sources }

CLI 옵션은 `claude mcp add --help`와 `codex mcp add --help`를 기준으로 확인했습니다. [Claude Code MCP](https://code.claude.com/docs/en/mcp), [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp?surface=cli), [로컬 Desktop 서버 설정](https://modelcontextprotocol.io/docs/develop/connect-local-servers)을 참고하세요. 실제 호스트 연동이 확인됐다는 뜻은 아니므로 [연결을 직접 검증](maintenance.md#verify-installation)하세요.

유지보수자는 해당 커밋을 체크아웃한 뒤 Python 3.12로 번들을 빌드할 수 있습니다(빌드 자체에는 의존성 설치 불필요).

```powershell
python -I -B scripts/build_mcpb.py --output dist/mcpb
```

빌드마다 새 출력 폴더를 사용하세요. 빌더는 서명되지 않은 번들, `.sha256`, 해당 번들 해시를 담은 `server.json`을 생성합니다. 저장소의 `server.json`은 URL이 자리표시자인 템플릿이므로 승인된 새 릴리스에는 생성 결과를 사용하세요. [MCPB 매니페스트](https://github.com/modelcontextprotocol/mcpb/blob/main/MANIFEST.md)와 [Registry 패키지 형식](https://modelcontextprotocol.io/registry/package-types#mcpb-packages)을 참고하세요.
