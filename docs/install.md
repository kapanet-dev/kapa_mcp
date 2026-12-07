<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 설치 및 연결 { #install-and-connect }

Claude Code 또는 Codex를 사용할 프로젝트 폴더에서 일반 권한의 터미널을 열고, 모든 단계에서 그 터미널을 유지하세요. **1. 준비 → 2. 설치 → 3. 연결 → 4. 확인** 순서로 진행하세요. 각 단계에서 내 운영체제의 블록만 통째로 복사해 **같은 터미널**에 붙여 넣으세요. 오류가 나오면 다음 단계로 넘어가지 마세요. 경로를 직접 입력하거나 API 키를 만들 필요가 없습니다. 사용을 마치면 **[5. 제거](maintenance.md#uninstall)**로 이동하세요.

## 1. 경로와 준비물 설정 { #choose-a-reviewed-revision }

기본 설치는 [PyPI의 `kapa-mcp==0.2.1`](https://pypi.org/project/kapa-mcp/0.2.1/)입니다. 서버 실행 명령은 `uvx --python 3.12 kapa-mcp==0.2.1`이며, 다음 블록은 클라이언트에 전달할 두 환경 변수를 설정합니다. 어느 하나라도 빠지면 서버가 설정 오류로 종료됩니다. `KAPA_WORKSPACE`는 내 홈 아래 원본 복제 전용 폴더, `KAPA_JOBS_DIR`는 원본과 별개인 조판 출력 폴더입니다. 홈이 네트워크 드라이브로 리디렉션되거나 링크된 환경은 지원하지 않습니다. 로컬 홈을 가진 계정에서 진행하세요. 클라이언트는 사용할 것만 먼저 설치하세요: [Claude Desktop](https://claude.com/download), [Claude Code](https://code.claude.com/docs/en/setup), [Codex](https://developers.openai.com/codex/cli).

### Windows PowerShell { #windows-powershell }

```powershell
$env:KAPA_WORKSPACE = Join-Path $env:USERPROFILE 'kapa-workspace-pypi'
$env:KAPA_JOBS_DIR = Join-Path $env:USERPROFILE 'kapa-jobs'
$env:KAPA_TRANSPORT = 'stdio'
$package = 'kapa-mcp==0.2.1'
$serverArgs = @('--python', '3.12', $package)
$uvBin = Join-Path $env:USERPROFILE '.local/bin'
if (($env:Path -split ';') -notcontains $uvBin) { $env:Path = "$uvBin;$env:Path" }
foreach ($tool in @{ uv = 'astral-sh.uv'; git = 'Git.Git' }.GetEnumerator()) {
    if (-not (Get-Command $tool.Key -ErrorAction SilentlyContinue)) {
        if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw 'Windows App Installer (winget) is required' }
        winget install --id $tool.Value --exact --source winget --accept-source-agreements --accept-package-agreements --disable-interactivity
        if ($LASTEXITCODE -ne 0) { throw "Installation failed: $($tool.Key)" }
    }
}
$paths = $env:Path, [Environment]::GetEnvironmentVariable('Path', 'Machine'), [Environment]::GetEnvironmentVariable('Path', 'User')
$env:Path = (($paths -join ';') -split ';' | Where-Object { $_ } | Select-Object -Unique) -join ';'
$uvx = (Get-Command uvx -CommandType Application -TotalCount 1 -ErrorAction Stop).Source
uv --version
if ($LASTEXITCODE -ne 0) { throw 'uv check failed' }
git --version
if ($LASTEXITCODE -ne 0) { throw 'Git check failed' }
uv python install 3.12
if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 installation failed' }
```

Windows에 `winget`이 없다면 Microsoft Store에서 **앱 설치 관리자(App Installer) → 설치/업데이트** 후 PowerShell을 다시 열고 이 블록부터 실행하세요. Git 설치 시 Windows가 관리자 권한을 요청하면 게시자를 확인한 후 **예**를 누르세요. 성공하면 `uv 0.…`, `git version 2.…`, Python `3.12.…` 설치 또는 이미 설치됨 메시지가 나옵니다.

### macOS / Linux (bash·zsh) { #macos-linux }

Git이 없다면 macOS에서는 아래 블록에서 열린 창의 **설치 → 동의**를 누르고 설치 완료 후 블록을 다시 실행하세요. Linux에서 `sudo`가 묻는 암호는 내 Linux 계정 암호입니다(입력 중 표시되지 않습니다).

```bash
export KAPA_WORKSPACE="$HOME/kapa-workspace-pypi"
export KAPA_JOBS_DIR="$HOME/kapa-jobs"
export KAPA_TRANSPORT=stdio
package='kapa-mcp==0.2.1'
server_args=(--python 3.12 "$package")
case ":$PATH:" in
  *":$HOME/.local/bin:"*) ;;
  *) export PATH="$HOME/.local/bin:$PATH" ;;
esac
(
  set -e
  if [ "$(uname -s)" = Darwin ]; then
    if ! xcode-select -p >/dev/null 2>&1; then
      xcode-select --install
      exit 1
    fi
  elif ! command -v git >/dev/null || ! command -v curl >/dev/null || ! command -v shasum >/dev/null; then
    if command -v apt-get >/dev/null; then
      sudo apt-get update && sudo apt-get install -y git curl perl
    elif command -v dnf >/dev/null; then
      sudo dnf install -y git curl perl-Digest-SHA
    elif command -v pacman >/dev/null; then
      sudo pacman -S --needed --noconfirm git curl perl
    else
      printf '%s\n' 'Install Git, curl and shasum using your distribution package manager.' >&2
      exit 1
    fi
  fi
  if ! command -v uv >/dev/null; then
    installer=$(mktemp)
    trap 'rm -f -- "$installer"' EXIT
    curl --fail --silent --show-error --location https://astral.sh/uv/install.sh -o "$installer"
    UV_NO_MODIFY_PATH=1 UV_INSTALL_DIR="$HOME/.local/bin" sh "$installer"
  fi
  uv --version
  git --version
  uv python install 3.12
) && uvx_path=$(command -v uvx)
```

성공하면 `uv 0.…`, `git version 2.…`, Python `3.12.…` 설치 또는 이미 설치됨 메시지가 나옵니다. Linux 설치 명령은 Debian/Ubuntu, Fedora, Arch 계열을 대상으로 합니다.

## 2. PyPI 패키지로 설치 { #pypi-install }

### 공개 원본 복제 { #clone-upstreams }

아래 명령은 PyPI의 0.2.1에서 설치 도구를 실행합니다. Windows 번들을 쓸 때도 먼저 이 단계를 실행하세요. 서버는 3단계에서 클라이언트가 시작하므로 여기서 따로 실행할 필요가 없습니다.

설치 도구가 `KAPA_WORKSPACE` 아래에 `kapa_edu_1`, `kapa_edu_2`, `kapa_skills`, `kapa_knowledge`를 공개 GitHub에서 복제하고 검토된 전체 커밋 SHA로 고정합니다. 같은 핀으로 재실행해도 원본을 덮어쓰지 않습니다. 개인 작업 폴더나 변경된 복제본은 재사용하지 않습니다.

**PowerShell**

```powershell
$env:KAPA_WORKSPACE = Join-Path $env:USERPROFILE 'kapa-workspace-pypi'
$env:KAPA_JOBS_DIR = Join-Path $env:USERPROFILE 'kapa-jobs'
$env:KAPA_TRANSPORT = 'stdio'
$uvBin = Join-Path $env:USERPROFILE '.local/bin'
if (($env:Path -split ';') -notcontains $uvBin) { $env:Path = "$uvBin;$env:Path" }
$uvx = (Get-Command uvx -CommandType Application -TotalCount 1 -ErrorAction Stop).Source
$package = 'kapa-mcp==0.2.1'
$serverArgs = @('--python', '3.12', $package)
& $uvx --python 3.12 --from $package kapa-mcp-setup --workspace $env:KAPA_WORKSPACE
if ($LASTEXITCODE -ne 0) { throw 'Source setup failed; stop here' }
New-Item -ItemType Directory -Force -Path $env:KAPA_JOBS_DIR -ErrorAction Stop | Out-Null
```

**bash·zsh**

```bash
export KAPA_WORKSPACE="$HOME/kapa-workspace-pypi"
export KAPA_JOBS_DIR="$HOME/kapa-jobs"
export KAPA_TRANSPORT=stdio
export PATH="$HOME/.local/bin:$PATH"
uvx_path=$(command -v uvx) || return 1 2>/dev/null || exit 1
package='kapa-mcp==0.2.1'
server_args=(--python 3.12 "$package")
"$uvx_path" --python 3.12 --from "$package" kapa-mcp-setup --workspace "$KAPA_WORKSPACE" &&
  mkdir -p -- "$KAPA_JOBS_DIR"
```

성공하면 마지막에 `# Snapshots installed.` 문구가 표시됩니다. 설치 도구가 출력한 환경 변수 예시는 **붙여 넣지 마세요**. 출력 예시의 작업 폴더는 `<workspace>/_kapa_jobs`이지만, 이 안내는 `<home>/kapa-jobs`를 사용합니다. PyPI 경로는 패키지 버전을 고정하지만 저장소의 `uv.lock`을 적용하지 않습니다. Windows MCPB는 릴리스의 잠금 파일을 사용합니다.

### 기존 조직 주소에서 이전 { #organization-migration }

이전 설치와 별도로 진행하려면 위 블록에서 자동 지정한 `kapa-workspace-pypi`를 그대로 사용하세요. `pacappkor` 주소를 쓰던 설치의 기존 스냅샷을 재사용해야 한다면 [업데이트 조건](maintenance.md#update)을 먼저 확인하세요. `kapanet` 주소가 마커에 남아 있거나 조건이 맞지 않으면 기존 데이터를 보존하고 새 전용 작업공간을 사용하세요. 주소나 마커를 직접 바꾸지 마세요.

## 3. 사용할 클라이언트 연결

- **Claude Desktop:** 기본은 [PyPI 수동 stdio(JSON)](#claude-desktop-local-stdio)입니다. Windows에서는 대신 [v0.2.1 MCPB](#mcpb-pilot-windows)를 사용할 수 있습니다. 두 경로를 동시에 등록하지 마세요.
- **Claude Code:** [프로젝트에 등록](#use-with-claude-code)하세요.
- **Codex:** [CLI로 등록](#use-with-codex)하세요.

### Claude Desktop: Windows MCPB 설치 (선택) { #mcpb-pilot-windows }

[v0.2.1 GitHub 릴리스](https://github.com/kapanet-dev/kapa_mcp/releases/tag/v0.2.1)(태그 커밋 `b23dc7e`)의 [번들](https://github.com/kapanet-dev/kapa_mcp/releases/download/v0.2.1/kapa-mcp-0.2.1.mcpb)과 [`.sha256`](https://github.com/kapanet-dev/kapa_mcp/releases/download/v0.2.1/kapa-mcp-0.2.1.mcpb.sha256)을 내려받습니다. 예상 SHA-256은 `373fdad1a2984c6f4ed5de6980be0d81886876d75245f1ce54f2ef0600c76b17`입니다. **확장 설치는 Windows만 지원**합니다. macOS/Linux 블록은 다운로드와 해시 확인 전용이며 확장을 열지 않습니다.

**PowerShell**

```powershell
& {
    $ErrorActionPreference = 'Stop'
    $tag = 'v0.2.1'
    $asset = 'kapa-mcp-0.2.1.mcpb'
    $expected = '373fdad1a2984c6f4ed5de6980be0d81886876d75245f1ce54f2ef0600c76b17'
    $dir = Join-Path $env:USERPROFILE "kapa-downloads/$tag"
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $bundle = Join-Path $dir $asset
    $base = "https://github.com/kapanet-dev/kapa_mcp/releases/download/$tag"
    Invoke-WebRequest -UseBasicParsing -Uri "$base/$asset" -OutFile $bundle
    Invoke-WebRequest -UseBasicParsing -Uri "$base/$asset.sha256" -OutFile "$bundle.sha256"
    if ((Get-Content -Raw -LiteralPath "$bundle.sha256").Trim() -ne "$expected  $asset" -or
        (Get-FileHash -Algorithm SHA256 -LiteralPath $bundle).Hash -ne $expected) {
        throw 'SHA-256 mismatch; do not open the bundle'
    }
    Write-Output "SHA-256 OK: $bundle"
}
```

**bash·zsh (다운로드·검증만)**

```bash
(
  set -e
  tag='v0.2.1'
  asset='kapa-mcp-0.2.1.mcpb'
  expected='373fdad1a2984c6f4ed5de6980be0d81886876d75245f1ce54f2ef0600c76b17'
  dir="$HOME/kapa-downloads/$tag"
  base="https://github.com/kapanet-dev/kapa_mcp/releases/download/$tag"
  mkdir -p -- "$dir"
  cd -- "$dir"
  curl -fsSL "$base/$asset" -o "$asset"
  curl -fsSL "$base/$asset.sha256" -o "$asset.sha256"
  test "$(cat "$asset.sha256")" = "$expected  $asset"
  shasum -a 256 -c "$asset.sha256"
)
```

성공하면 PowerShell은 `SHA-256 OK: …`, bash·zsh는 `kapa-mcp-0.2.1.mcpb: OK`를 표시합니다. 실패하면 파일을 열지 마세요. 해시는 다운로드 무결성을 확인하지만 서명되지 않은 번들의 게시자 신원을 보증하지 않습니다.

#### 확장 열기 및 설정 { #mcpb-desktop-settings }

해시가 일치한 뒤 다음 블록으로 다운로드 폴더를 열고 설정에 넣을 두 절대 경로를 출력하세요.

```powershell
$env:KAPA_WORKSPACE = Join-Path $env:USERPROFILE 'kapa-workspace-pypi'
$env:KAPA_JOBS_DIR = Join-Path $env:USERPROFILE 'kapa-jobs'
Write-Output "KAPA workspace: $env:KAPA_WORKSPACE"
Write-Output "KAPA jobs directory: $env:KAPA_JOBS_DIR"
Invoke-Item -LiteralPath (Join-Path $env:USERPROFILE 'kapa-downloads/v0.2.1')
```

1. **KAPA MCP (local)**이 이미 같은 버전으로 설치되어 있다면 다시 설치하지 마세요. 이전 버전이나 수동 등록이 있다면 [해당 등록을 제거](maintenance.md#uninstall)한 뒤 진행하세요. 탐색기에서 `kapa-mcp-0.2.1.mcpb`를 더블 클릭하세요. 연결 앱이 없다면 Claude Desktop을 열고 **설정(Settings) → 확장 프로그램(Extensions)** 화면에 파일을 끌어다 놓으세요.
2. **Install(설치)**을 누르세요. **KAPA workspace**와 **KAPA jobs directory**에 방금 출력된 해당 경로를 각각 복사해 넣으세요. 폴더 선택 창이 열리면 주소 표시줄에 경로를 붙여 넣고 Enter를 누른 뒤 **폴더 선택**을 누르세요.
3. **Save(저장)**가 표시되면 누르고, Claude Desktop을 완전히 종료한 뒤 다시 열어 [연결을 확인](maintenance.md#verify-installation)하세요.

MCPB 0.4의 `uv` 런타임을 지원하는 앱이 필요합니다. 첫 실행에는 Python 및 잠금 파일에 지정된 의존성 다운로드가 필요할 수 있습니다. 실제 Desktop 확장 설치·업데이트·제거는 **미시험**입니다. MCP Registry에는 [`io.github.kapanet-dev/kapa-mcp` 0.2.1](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.kapanet-dev/kapa-mcp)이 등록되어 있습니다.

### Claude Code 연결 { #use-with-claude-code }

앞에서 프로젝트 폴더에 연 같은 터미널에서 1·2단계에 이어 아래 블록을 실행하세요. `--scope local`은 현재 프로젝트에만 적용됩니다. 같은 이름의 등록이 이미 있으면 덮어쓰지 않습니다. 바꾸려면 [기존 등록을 제거](maintenance.md#uninstall)한 뒤 다시 실행하세요.

**PowerShell**

```powershell
$env:KAPA_WORKSPACE = Join-Path $env:USERPROFILE 'kapa-workspace-pypi'
$env:KAPA_JOBS_DIR = Join-Path $env:USERPROFILE 'kapa-jobs'
$env:KAPA_TRANSPORT = 'stdio'
$uvBin = Join-Path $env:USERPROFILE '.local/bin'
if (($env:Path -split ';') -notcontains $uvBin) { $env:Path = "$uvBin;$env:Path" }
$uvx = (Get-Command uvx -CommandType Application -TotalCount 1 -ErrorAction Stop).Source
$package = 'kapa-mcp==0.2.1'
$serverArgs = @('--python', '3.12', $package)
Get-Command claude -ErrorAction Stop | Out-Null
& { $ErrorActionPreference = "Continue"; claude mcp get kapa *> $null }
if ($LASTEXITCODE -ne 0) {
    claude mcp add --scope local --transport stdio kapa --env "KAPA_WORKSPACE=$env:KAPA_WORKSPACE" --env "KAPA_JOBS_DIR=$env:KAPA_JOBS_DIR" --env 'KAPA_TRANSPORT=stdio' -- $uvx @serverArgs
    if ($LASTEXITCODE -ne 0) { throw 'Claude Code registration failed' }
}
```

**bash·zsh**

```bash
export KAPA_WORKSPACE="$HOME/kapa-workspace-pypi"
export KAPA_JOBS_DIR="$HOME/kapa-jobs"
export KAPA_TRANSPORT=stdio
export PATH="$HOME/.local/bin:$PATH"
uvx_path=$(command -v uvx) || return 1 2>/dev/null || exit 1
package='kapa-mcp==0.2.1'
server_args=(--python 3.12 "$package")
claude mcp get kapa >/dev/null 2>&1 ||
  claude mcp add --scope local --transport stdio kapa --env "KAPA_WORKSPACE=$KAPA_WORKSPACE" --env "KAPA_JOBS_DIR=$KAPA_JOBS_DIR" --env KAPA_TRANSPORT=stdio -- "$uvx_path" "${server_args[@]}"
```

성공하면 새 등록 시 `Added` 메시지가 나오며, 이미 등록된 경우 출력 없이 기존 설정을 유지합니다.

### Codex 연결 { #use-with-codex }

`.mcpb`를 Codex에 설치하지 않습니다. 아래 명령이 TOML 설정을 기록합니다. `kapa`가 이미 등록되어 있으면 그대로 둡니다. 바꾸려면 [기존 등록을 제거](maintenance.md#uninstall)한 뒤 다시 실행하세요.

**PowerShell**

```powershell
$env:KAPA_WORKSPACE = Join-Path $env:USERPROFILE 'kapa-workspace-pypi'
$env:KAPA_JOBS_DIR = Join-Path $env:USERPROFILE 'kapa-jobs'
$env:KAPA_TRANSPORT = 'stdio'
$uvBin = Join-Path $env:USERPROFILE '.local/bin'
if (($env:Path -split ';') -notcontains $uvBin) { $env:Path = "$uvBin;$env:Path" }
$uvx = (Get-Command uvx -CommandType Application -TotalCount 1 -ErrorAction Stop).Source
$package = 'kapa-mcp==0.2.1'
$serverArgs = @('--python', '3.12', $package)
Get-Command codex -ErrorAction Stop | Out-Null
& { $ErrorActionPreference = "Continue"; codex mcp get kapa *> $null }
if ($LASTEXITCODE -ne 0) {
    codex mcp add kapa --env "KAPA_WORKSPACE=$env:KAPA_WORKSPACE" --env "KAPA_JOBS_DIR=$env:KAPA_JOBS_DIR" --env 'KAPA_TRANSPORT=stdio' -- $uvx @serverArgs
    if ($LASTEXITCODE -ne 0) { throw 'Codex registration failed' }
}
```

**bash·zsh**

```bash
export KAPA_WORKSPACE="$HOME/kapa-workspace-pypi"
export KAPA_JOBS_DIR="$HOME/kapa-jobs"
export KAPA_TRANSPORT=stdio
export PATH="$HOME/.local/bin:$PATH"
uvx_path=$(command -v uvx) || return 1 2>/dev/null || exit 1
package='kapa-mcp==0.2.1'
server_args=(--python 3.12 "$package")
codex mcp get kapa >/dev/null 2>&1 ||
  codex mcp add kapa --env "KAPA_WORKSPACE=$KAPA_WORKSPACE" --env "KAPA_JOBS_DIR=$KAPA_JOBS_DIR" --env KAPA_TRANSPORT=stdio -- "$uvx_path" "${server_args[@]}"
```

성공하면 새 등록 시 등록 성공 메시지가 나오며, 이미 등록된 경우 출력 없이 기존 설정을 유지합니다.

#### Codex TOML 위치 { #codex-toml-alternative }

명령이 관리하는 파일은 `~/.codex/config.toml`입니다. `CODEX_HOME`을 따로 지정했다면 그 폴더의 `config.toml`을 사용합니다. 직접 편집할 필요는 없습니다.

### Claude Desktop: PyPI 수동 stdio 설정 { #claude-desktop-local-stdio }

MCPB 확장을 설치하지 않은 경우에만 실행하세요. **Claude Desktop을 완전히 종료한 뒤** 실행합니다. `claude_desktop_config.json`에 `uvx --python 3.12 kapa-mcp==0.2.1`을 등록합니다. 다른 로컬 서버 항목은 그대로 두고 `mcpServers.kapa`만 추가합니다. 같은 이름의 다른 설정이 있거나 파일이 잘못된 JSON이면 실패하며 원본 파일을 덮어쓰지 않습니다. Linux는 공식 Desktop 경로가 아니므로 위 CLI 절을 사용하세요.

**PowerShell**

```powershell
$env:KAPA_WORKSPACE = Join-Path $env:USERPROFILE 'kapa-workspace-pypi'
$env:KAPA_JOBS_DIR = Join-Path $env:USERPROFILE 'kapa-jobs'
$env:KAPA_TRANSPORT = 'stdio'
$uvBin = Join-Path $env:USERPROFILE '.local/bin'
if (($env:Path -split ';') -notcontains $uvBin) { $env:Path = "$uvBin;$env:Path" }
$uvx = (Get-Command uvx -CommandType Application -TotalCount 1 -ErrorAction Stop).Source
$package = 'kapa-mcp==0.2.1'
$serverArgs = @('--python', '3.12', $package)
$config = Join-Path $env:APPDATA 'Claude/claude_desktop_config.json'
@'
import json, os, sys, tempfile
from pathlib import Path
p = Path(sys.argv[1])
data = json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else {}
servers = data.setdefault('mcpServers', {})
if not isinstance(servers, dict):
    raise SystemExit('mcpServers must be an object; nothing was changed.')
entry = dict(command=sys.argv[2], args=sys.argv[3:], env={
    key: os.environ[key] for key in ('KAPA_WORKSPACE', 'KAPA_JOBS_DIR', 'KAPA_TRANSPORT')})
if 'kapa' in servers and servers['kapa'] != entry:
    raise SystemExit('An existing kapa entry was left unchanged.')
if 'kapa' not in servers:
    servers['kapa'] = entry
    p.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=p.parent, delete=False) as f:
        json.dump(data, f, ensure_ascii=True, indent=2)
        f.write('\n')
    Path(f.name).replace(p)
print('kapa configured')
'@ | uv run --no-project --python 3.12 python -I - $config $uvx @serverArgs
if ($LASTEXITCODE -ne 0) { throw 'Desktop configuration failed' }
```

**macOS bash·zsh**

```bash
export KAPA_WORKSPACE="$HOME/kapa-workspace-pypi"
export KAPA_JOBS_DIR="$HOME/kapa-jobs"
export KAPA_TRANSPORT=stdio
export PATH="$HOME/.local/bin:$PATH"
uvx_path=$(command -v uvx) || return 1 2>/dev/null || exit 1
package='kapa-mcp==0.2.1'
server_args=(--python 3.12 "$package")
uv run --no-project --python 3.12 python -I - "$HOME/Library/Application Support/Claude/claude_desktop_config.json" "$uvx_path" "${server_args[@]}" <<'PY'
import json, os, sys, tempfile
from pathlib import Path
p = Path(sys.argv[1])
data = json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else {}
servers = data.setdefault('mcpServers', {})
if not isinstance(servers, dict):
    raise SystemExit('mcpServers must be an object; nothing was changed.')
entry = dict(command=sys.argv[2], args=sys.argv[3:], env={
    key: os.environ[key] for key in ('KAPA_WORKSPACE', 'KAPA_JOBS_DIR', 'KAPA_TRANSPORT')})
if 'kapa' in servers and servers['kapa'] != entry:
    raise SystemExit('An existing kapa entry was left unchanged.')
if 'kapa' not in servers:
    servers['kapa'] = entry
    p.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=p.parent, delete=False) as f:
        json.dump(data, f, ensure_ascii=True, indent=2)
        f.write('\n')
    Path(f.name).replace(p)
print('kapa configured')
PY
```

`kapa configured`가 표시되면 Desktop을 다시 열고 [연결을 확인](maintenance.md#verify-installation)하세요. GUI의 PATH에 의존하지 않도록 `uvx`의 절대 경로가 저장됩니다.

## 4. 확인 / 5. 제거

[확인 블록](maintenance.md#verify-installation)을 붙여 넣어 `Server: 0.2.1`, `Tools: 18`, 실제 기출 문항 ID를 확인하세요. 사용을 마치면 [클라이언트별 제거 블록](maintenance.md#uninstall)을 실행하세요.

## 명령 출처 및 번들 빌드 { #command-sources }

[Claude Code MCP](https://code.claude.com/docs/en/mcp), [Codex MCP](https://developers.openai.com/codex/mcp), [로컬 Desktop 서버 설정](https://modelcontextprotocol.io/docs/develop/connect-local-servers)을 참고하세요. 번들 재빌드와 배포는 [관리자 릴리스 절차](RELEASING.md)에 있습니다.
