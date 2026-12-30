---
title: "설치 확인·업데이트·제거 및 문제 해결"
description: "KAPA MCP의 서버 버전과 도구 목록, 실제 기출문항 조회를 확인하고 클라이언트별 업데이트, 등록 제거와 문제 해결 절차를 찾을 수 있습니다."
---
<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 연결 확인·업데이트·제거 { #verify-and-maintain }

[설치](install.md) 직후에는 등록 목록에 이름이 있는지만 보지 말고, **도구 22개 발견 → 실제 기출문항 읽기**까지 확인하세요. 사용을 중단하려면 [제거](#uninstall)로 이동하세요.

## 설치 성공 확인 { #verify-installation }

[설치할 때 사용한 터미널](install.md#choose-a-reviewed-revision)에서 아래 블록을 실행하세요. SDK가 PyPI의 0.3.2 서버를 로컬 stdio로 직접 시작해 서버 버전·도구 목록과 민법 기출 1문항을 확인합니다. 클라이언트 설정을 읽거나 수정하지 않고, 모델 호출이나 조판도 하지 않습니다. MCPB 사용자에게도 이 블록은 **PyPI 서버만** 확인합니다. 번들의 실제 연결은 이어지는 Desktop 앱 확인에서 확인하세요.

**PowerShell**

```powershell
@'
import asyncio, json, os, sys
from mcp import Client, StdioServerParameters

async def main():
    env = {key: os.environ[key] for key in ('KAPA_WORKSPACE', 'KAPA_JOBS_DIR', 'KAPA_TRANSPORT')}
    params = StdioServerParameters(command=sys.argv[1], args=sys.argv[2:], env=env)
    async with Client(params, mode='legacy', read_timeout_seconds=120) as client:
        info = client.server_info
        if info is None:
            raise SystemExit('No server info')
        print(f'Server: {info.version}')
        if info.version != '0.3.2':
            raise SystemExit('Unexpected server version')
        names = {tool.name for tool in (await client.list_tools()).tools}
        print(f'Tools: {len(names)}')
        if len(names) != 22 or 'kapa_read_question' not in names:
            raise SystemExit('Unexpected tool list')
        qid = 'edu/1/civil_law/36/01'
        result = await client.call_tool('kapa_read_question', {'question_id': qid})
        if result.is_error:
            raise SystemExit(result.content[0].text)
        q = json.loads(result.content[0].text)
        if q['id'] != qid or not q['content'].strip():
            raise SystemExit('Question content not found')
        print(f"Question: {q['id']} | {q['repo']}:{q['path']}")
        print(json.dumps({k: q.get(k) for k in ('revision', 'head_verified', 'dirty', 'warnings')}, ensure_ascii=True))

asyncio.run(main())
'@ | uv run --no-project --python 3.12 --with 'mcp==2.3.0' python -I - $uvx @serverArgs
if ($LASTEXITCODE -ne 0) { throw 'MCP verification failed' }
```

**bash·zsh**

```bash
uv run --no-project --python 3.12 --with 'mcp==2.3.0' python -I - "$uvx_path" "${server_args[@]}" <<'PY'
import asyncio, json, os, sys
from mcp import Client, StdioServerParameters

async def main():
    env = {key: os.environ[key] for key in ('KAPA_WORKSPACE', 'KAPA_JOBS_DIR', 'KAPA_TRANSPORT')}
    params = StdioServerParameters(command=sys.argv[1], args=sys.argv[2:], env=env)
    async with Client(params, mode='legacy', read_timeout_seconds=120) as client:
        info = client.server_info
        if info is None:
            raise SystemExit('No server info')
        print(f'Server: {info.version}')
        if info.version != '0.3.2':
            raise SystemExit('Unexpected server version')
        names = {tool.name for tool in (await client.list_tools()).tools}
        print(f'Tools: {len(names)}')
        if len(names) != 22 or 'kapa_read_question' not in names:
            raise SystemExit('Unexpected tool list')
        qid = 'edu/1/civil_law/36/01'
        result = await client.call_tool('kapa_read_question', {'question_id': qid})
        if result.is_error:
            raise SystemExit(result.content[0].text)
        q = json.loads(result.content[0].text)
        if q['id'] != qid or not q['content'].strip():
            raise SystemExit('Question content not found')
        print(f"Question: {q['id']} | {q['repo']}:{q['path']}")
        print(json.dumps({k: q.get(k) for k in ('revision', 'head_verified', 'dirty', 'warnings')}, ensure_ascii=True))

asyncio.run(main())
PY
```

`Server: 0.3.2`, `Tools: 22`, `Question: edu/1/civil_law/36/01 | kapa_edu_1:civil_law/36/01.tex`가 나와야 합니다. 이 문항은 실제로 `kapa_exam/first`에서 읽으며 `revision`은 `kapa_exam` 체크아웃의 핀 커밋입니다. `kapa_edu_1`은 저장소가 아니라 문서·문항 ID와 `repo` 필드에 쓰는 논리 별칭입니다. `head_verified`, `dirty`, `warnings`도 확인하고 경고를 숨기지 마세요. 조회 성공이 법적 정확성이나 공식 정답을 보증하지는 않습니다.

### 실제 앱에서 확인

사용하는 CLI의 등록만 확인하세요. 두 명령 모두 PowerShell과 bash·zsh에서 동일합니다. Claude Code는 등록했던 프로젝트에서 확인하세요.

```bash
claude mcp list
```

```bash
codex mcp list
```

Claude Code는 `kapa`에 `Connected`를 표시해야 합니다. Codex는 `kapa`에 `enabled`를 표시해야 합니다(등록 상태이며 연결 검사는 아닙니다). CLI 실행 인자에 `kapa-mcp==0.3.2`가 보여야 합니다. 다른 서버나 옛 설정을 가리키면 [제거](#uninstall) 후 다시 등록하세요. 앱을 새로 열고 Claude Code/Codex는 `/mcp`, Desktop은 **설정 → 확장 프로그램**(MCPB) 또는 **설정 → 개발자**(수동)에서 상태를 확인하세요. 연결이 확인되면 대화창에 아래 문장을 붙여 넣고 Enter를 누르세요. CLI 목록에 이름이 있는 것만으로는 실제 앱 연결이 확인되지 않습니다.

```text
KAPA의 kapa_read_question 도구에 question_id="edu/1/civil_law/36/01"을 전달해 36회 감정평가사 1차 민법 1번 원문을 읽어줘. 파일 경로, 리비전, 경고도 알려줘. 조판은 하지 마.
```

### 의존성 스냅샷 일치 확인 { #consistent-dependency-snapshots }

`upstream_pins.json`의 `kapa_skills` 핀은 같은 파일의 `kapa_knowledge` 스냅샷에 들어 있는 `deps.lock`과 일치해야 합니다. 깨끗한 설치에서 `version_unresolved`가 나온다면 실제 리비전·변경 상태·잠금 파일 출처의 불일치를 조사하세요. 원본 잠금 파일을 수정하거나 경고를 숨기지 마세요. 고정된 메타데이터도 별도 출처 확인이 필요하며 과거 조문 원문, 법적 정확성, 근거 범위의 완전성을 보장하지 않습니다.

**유지보수자가 핀을 변경할 때:** 작업트리가 아닌 새 지식 커밋의 `deps.lock`에서 `kapa_skills.commit`을 제안된 핀과 비교하고 다른 원본 의존성 매니페스트도 확인하세요. 그 커밋에서 `tests/fixtures/knowledge-deps.lock`을 갱신한 뒤 `uv run --locked --extra test pytest -q tests/test_dependency_pins.py`를 실행하세요. 오프라인 테스트는 테스트 자료와 패키지의 핀을 비교하므로 자료의 출처는 유지보수자가 확인해야 합니다. 새 임시 작업공간에서 설치 및 위 검증을 반복하세요. 설치 도구는 검증을 통과시키기 위해 원본을 수정하지 않습니다.

## 업데이트 { #update }

내가 실행한 서버와 작업공간에 쓰는 다른 프로세스를 중지하고 기존 조판 결과와 로컬 변경을 보존하세요. 새 버전이 나오면 그 릴리스가 제공하는 설치 안내를 따르세요. 아래 명령은 **현재 터미널에서 선택한 버전**에 맞게 설치 관리 원본만 동기화합니다. 설치 관리 원본은 선택한 패키지 버전에 포함된 핀(`kapa_exam`, `kapa_skills`, `kapa_knowledge`)으로만 이동하며 최신 브랜치를 따라가지 않습니다. 새 버전의 핀을 받으려면 `uv cache clean kapa-mcp` 후 다시 실행하세요. 클라이언트 등록과 번들은 변경하지 않습니다.

**PowerShell**

```powershell
if (-not $uvx -or -not $package -or -not $env:KAPA_WORKSPACE) { throw 'Run the installation prerequisites first' }
& $uvx --python 3.12 --from $package kapa-mcp-setup --workspace $env:KAPA_WORKSPACE --update
if ($LASTEXITCODE -ne 0) { throw 'Update failed; inspect before restarting' }
```

**bash·zsh**

```bash
test -n "$uvx_path" && test -n "$package" && test -n "$KAPA_WORKSPACE" &&
  "$uvx_path" --python 3.12 --from "$package" kapa-mcp-setup --workspace "$KAPA_WORKSPACE" --update
```

`# Snapshots installed.`가 표시되면 [연결을 다시 확인](#verify-installation)하세요. 실제 Desktop 확장 업데이트는 **미시험**입니다.

문제가 있는 릴리스는 태그나 배포본을 지우지 않고 이전 동작을 담은 **새 버전**으로 바로잡습니다. 특정 버전을 계속 쓰려면 설치 안내의 `kapa-mcp==<버전>`처럼 버전을 고정하세요.

HEAD가 요청한 핀과 이미 같아도, 변경 없는 설치 관리 detached HEAD와 일치하는 origin·기존 마커가 필요합니다. 수정된 HEAD, 브랜치, 누락·잘못된 마커, 링크, 미추적·무시 파일, 변경을 숨기는 Git 인덱스 플래그는 거부합니다. 마커가 없는 기존 체크아웃은 자동 인수하지 않습니다. 개인 체크아웃을 초기화하지 말고 새 작업공간을 사용하세요.

새 복제는 작업공간 안의 임시 폴더 `.kapa-setup-<저장소>-<임의값>.partial`에서 받고, 핀 커밋 체크아웃과 마커 기록을 마친 뒤에만 대상 폴더 이름으로 바꿉니다. 복제 중 중단되거나 네트워크 오류가 나도 대상 폴더는 생기지 않으므로 같은 명령을 다시 실행하면 됩니다. 재실행은 모든 대상의 안전 검사를 통과한 다음, 이번 실행이 다루는 저장소 이름과 설치 도구 자체 표식(`kapa-setup-staging.json`)이 모두 맞는 임시 폴더만 지우고 새로 복제합니다. 이름만 비슷하거나 표식이 없거나 다른 파일이 섞인 폴더는 지우지 않고 거부하니 내용을 확인한 뒤 직접 정리하세요. 이미 완성된 저장소는 다시 받지 않습니다.

`--update`도 중단 후 같은 명령을 다시 실행하면 이어서 완료됩니다. 새 핀 커밋을 먼저 fetch하고(객체만 받으며 체크아웃은 그대로), 이전·새 커밋을 적은 설치 도구 자체 저널(`.git/kapa-setup-update.json`)을 원자적으로 기록한 뒤 checkout하고, HEAD가 핀과 같고 변경이 없음을 확인한 다음 마커를 원자적으로 바꾸고 저널을 지웁니다. fetch 중이나 그 직후 중단되면 이전 체크아웃과 마커가 그대로 남습니다. 저널이 있으면 `--update` 없는 실행은 거부하고, `--update` 재실행은 중단된 checkout이 남긴 상태일 때만 남은 Git 잠금 파일(`index.lock`, `HEAD.lock`)을 지우고 새 커밋으로 강제 checkout해 마무리합니다. 그 조건은 다음과 같습니다. Git은 인덱스를 한 번에 기록하므로 인덱스 전체가 이전 또는 새 커밋 한쪽과 경로·파일 모드·내용까지 정확히 같아야 하고(작업 파일을 되돌려도 스테이징된 편집·모드 변경·삭제·이름 변경·새 파일·`git add -N`·충돌 단계는 거부), skip-worktree·assume-unchanged 플래그와 sparse checkout·split index도 거부하며, 변경된 각 파일은 이전 또는 새 커밋 내용과 같아야 합니다(Git이 실행 비트를 추적하는 `core.fileMode=true` 환경에서는 실행 비트까지). 단, 두 커밋 사이에 바뀐 파일은 Git이 교체하던 중일 수 있으므로 없거나 새 내용의 앞부분만 쓰인 상태도 받아들입니다. 이런 상태를 사용자가 만든 경우와 구별할 수는 없지만, 복원되는 내용이 그 커밋의 파일 그대로이므로 잃는 내용은 없습니다. 그 사이 핀이 더 새로워졌으면 저널의 커밋으로 마무리한 뒤 이어서 업데이트합니다. 어느 쪽과도 다른 내용(사용자 편집)이나 새 파일·무시 파일, 브랜치, 형식이 틀리거나 다른 도구·origin의 저널은 지우지 않고 거부하니 내용을 확인한 뒤 되돌리거나 새 작업공간을 사용하세요. 원본 저장소 세 개를 하나의 트랜잭션으로 묶지는 않으므로 일부 저장소만 업데이트된 채 멈출 수 있지만 재실행이 나머지를 완료합니다. 사용자 파일은 자동 삭제하지 않습니다. 기존 근거 묶음과 조판 계획은 새 리비전에서 유효하지 않을 수 있습니다. 필요하면 묶음을 검증하고 원문을 다시 읽고 새 계획을 만드세요. 경고와 출력 파일은 보존하세요.

## 제거 { #uninstall }

서버와 앱을 종료한 뒤 해당 설치 방식의 블록을 실행하세요. 아래 명령은 `kapa` 등록만 제거하고 원본·조판 결과·다른 서버 설정은 삭제하지 않습니다. 제거를 반복해도 등록이 없으면 건너뜁니다. 실제 Desktop 확장 제거는 **미시험**입니다.

### Claude Code

등록했던 프로젝트에서 실행하세요. 제거 후 다시 `claude mcp list`를 실행했을 때 해당 프로젝트의 `kapa`가 없어야 합니다.

**PowerShell**

```powershell
& { $ErrorActionPreference = "Continue"; claude mcp get kapa *> $null }
if ($LASTEXITCODE -eq 0) {
    claude mcp remove kapa --scope local
    if ($LASTEXITCODE -ne 0) { throw 'Claude Code removal failed' }
}
```

**bash·zsh**

```bash
if claude mcp get kapa >/dev/null 2>&1; then
  claude mcp remove kapa --scope local
fi
```

### Codex

제거 후 다시 `codex mcp list`를 실행했을 때 `kapa`가 없어야 합니다.

**PowerShell**

```powershell
& { $ErrorActionPreference = "Continue"; codex mcp get kapa *> $null }
if ($LASTEXITCODE -eq 0) {
    codex mcp remove kapa
    if ($LASTEXITCODE -ne 0) { throw 'Codex removal failed' }
}
```

**bash·zsh**

```bash
if codex mcp get kapa >/dev/null 2>&1; then
  codex mcp remove kapa
fi
```

### Claude Desktop MCPB

Desktop을 열고 **설정 → 확장 프로그램 → KAPA MCP (local) → 제거(Uninstall)**를 누르세요. 목록에 없다면 이미 제거된 상태입니다. 확인 창이 나오면 **제거**를 누르고 앱을 다시 시작하세요.

### Claude Desktop 수동 stdio

Desktop을 완전히 종료한 상태에서 실행하세요. `kapa removed (or already absent)`가 표시되면 Desktop을 다시 열고 KAPA 도구가 사라졌는지 확인하세요.

**PowerShell**

```powershell
$config = Join-Path $env:APPDATA 'Claude/claude_desktop_config.json'
@'
import json, sys, tempfile
from pathlib import Path
p = Path(sys.argv[1])
if p.exists():
    data = json.loads(p.read_text(encoding='utf-8-sig'))
    servers = data.get('mcpServers', {})
    if not isinstance(servers, dict):
        raise SystemExit('mcpServers must be an object; nothing was changed.')
    if 'kapa' in servers:
        del servers['kapa']
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=p.parent, delete=False) as f:
            json.dump(data, f, ensure_ascii=True, indent=2)
            f.write('\n')
        Path(f.name).replace(p)
print('kapa removed (or already absent)')
'@ | uv run --no-project --python 3.12 python -I - $config
if ($LASTEXITCODE -ne 0) { throw 'Desktop configuration removal failed' }
```

**macOS bash·zsh**

```bash
uv run --no-project --python 3.12 python -I - "$HOME/Library/Application Support/Claude/claude_desktop_config.json" <<'PY'
import json, sys, tempfile
from pathlib import Path
p = Path(sys.argv[1])
if p.exists():
    data = json.loads(p.read_text(encoding='utf-8-sig'))
    servers = data.get('mcpServers', {})
    if not isinstance(servers, dict):
        raise SystemExit('mcpServers must be an object; nothing was changed.')
    if 'kapa' in servers:
        del servers['kapa']
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=p.parent, delete=False) as f:
            json.dump(data, f, ensure_ascii=True, indent=2)
            f.write('\n')
        Path(f.name).replace(p)
print('kapa removed (or already absent)')
PY
```

등록을 제거하면 서버가 자동 실행되지 않습니다. 원본과 출력 폴더는 그대로 남고 `uvx`는 필요한 실행 파일을 캐시합니다. 공유 캐시를 지울 필요는 없습니다.

## 문제 해결 { #troubleshooting }

- **실행 파일을 찾을 수 없음:** PATH에서 Git과 uvx를 확인하세요. GUI에는 실행 파일의 절대 경로를 사용하고 재시작하세요.
- **환경 변수 또는 설정 오류:** 두 디렉터리의 절대 경로를 클라이언트 설정에 넣으세요. 터미널에서 내보낸 변수는 GUI에 전달되지 않을 수 있습니다.
- **잘못된 출력 경로:** 원본 저장소 밖의 홈 하위 `kapa-jobs`를 사용하세요. 심볼릭 링크·Windows 정션·리디렉션된 디렉터리는 거부합니다.
- **`origin does not match`** 오류가 나면 [기존 작업공간 이전](install.md#migrate-workspace)의 표와 원본 세 곳의 주소를 대조하고 새 전용 폴더에 설치하세요.
- **대상 또는 변경 상태 불일치:** 데이터를 보존하고 새 전용 작업공간을 쓰세요. 강제 실행·초기화·정리로 우회하거나 설치 마커를 편집하지 마세요.
- **Git 소유권 오류:** 내 계정이 소유한 작업공간을 쓰세요. 설치 도구는 전역 safe-directory 설정을 변경하지 않습니다.
- **핀 누락 또는 네트워크 오류:** 선택한 커밋과 공개 GitHub 접속을 확인하세요. SHA를 브랜치로 바꾸거나 TLS 검사를 끄지 마세요.
- **Windows의 긴 경로:** 깊게 중첩된 프로필에서 `Git operation failed`가 나면 경로 길이도 확인하세요. 짧은 로컬 프로필 경로를 가진 계정에서 설치를 다시 시작하세요. 기존 복제본을 강제로 초기화하지 마세요.
- **터미널이 멈춘 것처럼 보임:** stdio는 채팅 입력이 아니라 MCP 메시지를 기다립니다. 클라이언트에서 실행하세요. stdout은 프로토콜 전용입니다.
- **TeX·글꼴이 없음:** 조회는 가능합니다. 신뢰할 수 있는 원본의 조판 준비물을 별도로 설치하세요. 글자가 빠진 결과를 성공으로 보지 마세요.
- **`kapa-data` 문제:** `kapa` 설치 확인과 무관합니다. 거래 조회가 `no_data`이면 검증된 스냅샷의 정상 0건이고, `no_active_release`나 `active_snapshot_unverified`는 스냅샷이 없거나 손상·미검증이라는 뜻이므로 0건으로 읽지 마세요. 진단은 [kapa_runtime RUNBOOK](https://github.com/kapanet-dev/kapa_runtime/blob/main/docs/RUNBOOK.md#로컬-조회-mcp-stdio)을 따르고, `kapa`가 대신 조회하거나 공개 데이터로 대체하지 않습니다.
- **HTTP:** 이 설치 안내는 로컬 stdio만 사용합니다. 선택 기능은 [인증된 루프백 안내](https://github.com/kapanet-dev/kapa_mcp/blob/main/examples/private-http.md)를 참고하세요. 숫자 루프백 주소, 유효한 bearer, Host/Origin 검사 및 터널 금지 원칙을 지키세요.

## 문서 유지보수 { #documentation-maintenance }

문서의 직접 의존성 버전은 `requirements-docs.txt`에 고정돼 있고 런타임과 분리돼 있습니다(전이 의존성은 해시로 고정되지 않습니다). Python 3.12 격리 가상환경에서 `python -m pip install -r requirements-docs.txt`로 설치하세요. Zensical은 기존 `mkdocs.yml`을 사용합니다.

저장소 루트에서 `zensical serve --dev-addr 127.0.0.1:8000`을 실행하고 터미널에 표시된 주소에서 문서를 미리 보세요. 종료하려면 Ctrl+C를 누르세요.

배포 전에는 `zensical build --clean --strict`를 실행하세요. `site/`에서 기존 주소와 문서 내 링크, 프로젝트 바로가기, 로고, 면책 문구 및 한국어 검색을 확인하세요. CI는 PR에서 빌드하며 Pages는 main에서만 배포합니다. 유지보수자는 Pages 소스로 **GitHub Actions**를 선택해야 합니다. Pages는 정적 문서만 게시하며 MCP 서버나 패키지를 게시하지 않습니다.
