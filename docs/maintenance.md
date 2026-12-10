<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 연결 확인·업데이트·제거 { #verify-and-maintain }

[설치](install.md) 직후에는 등록 목록에 이름이 있는지만 보지 말고, **도구 18개 발견 → 실제 기출문항 읽기**까지 확인하세요. 사용을 중단하려면 [제거](#uninstall)로 이동하세요.

## 설치 성공 확인 { #verify-installation }

[설치할 때 사용한 터미널](install.md#choose-a-reviewed-revision)에서 아래 블록을 실행하세요. SDK가 PyPI의 0.2.1 서버를 로컬 stdio로 직접 시작해 서버 버전·도구 목록과 민법 기출 1문항을 확인합니다. 클라이언트 설정을 읽거나 수정하지 않고, 모델 호출이나 조판도 하지 않습니다. MCPB 사용자에게도 이 블록은 동일 버전의 **PyPI 서버만** 확인합니다. 번들의 실제 연결은 이어지는 Desktop 앱 확인에서 확인하세요.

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
        if info is None or info.version != '0.2.1':
            raise SystemExit(f'Expected server 0.2.1, got {info}')
        print(f'Server: {info.version}')
        names = {tool.name for tool in (await client.list_tools()).tools}
        print(f'Tools: {len(names)}')
        if len(names) != 18 or 'kapa_read_question' not in names:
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
        if info is None or info.version != '0.2.1':
            raise SystemExit(f'Expected server 0.2.1, got {info}')
        print(f'Server: {info.version}')
        names = {tool.name for tool in (await client.list_tools()).tools}
        print(f'Tools: {len(names)}')
        if len(names) != 18 or 'kapa_read_question' not in names:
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

`Server: 0.2.1`, `Tools: 18`, `Question: edu/1/civil_law/36/01 | kapa_edu_1:civil_law/36/01.tex`가 나와야 합니다. 0.2.1 wheel(구 4저장소 핀)에서 이 문항의 `revision`은 `48dccdd83fe017927c58c3f57e0dde0e23225ae8`(`kapa_edu_1`)이고, 기본 3저장소 핀(`kapa_exam`)을 담은 이후 빌드에서는 `kapa_exam` 체크아웃의 `c973b780a30bb9f8d9947a1e83879670ed341a14`입니다. 문서 ID·문항 ID·`repo` 별칭(`kapa_edu_1`)은 두 배치에서 같습니다. `head_verified`, `dirty`, `warnings`도 확인하고 경고를 숨기지 마세요. 조회 성공이 법적 정확성이나 공식 정답을 보증하지는 않습니다.

### 실제 앱에서 확인

사용하는 CLI의 등록만 확인하세요. 두 명령 모두 PowerShell과 bash·zsh에서 동일합니다. Claude Code는 등록했던 프로젝트에서 확인하세요.

```bash
claude mcp list
```

```bash
codex mcp list
```

Claude Code는 `kapa`에 `Connected`를 표시해야 합니다. Codex는 `kapa`에 `enabled`를 표시해야 합니다(등록 상태이며 연결 검사는 아닙니다). CLI 실행 인자에 `kapa-mcp==0.2.1`이 보여야 합니다. 이전 버전을 가리키면 [제거](#uninstall) 후 다시 등록하세요. 앱을 새로 열고 Claude Code/Codex는 `/mcp`, Desktop은 **설정 → 확장 프로그램**(MCPB) 또는 **설정 → 개발자**(수동)에서 상태를 확인하세요. 연결이 확인되면 대화창에 아래 문장을 붙여 넣고 Enter를 누르세요. CLI 목록에 이름이 있는 것만으로는 실제 앱 연결이 확인되지 않습니다.

```text
KAPA의 kapa_read_question 도구에 question_id="edu/1/civil_law/36/01"을 전달해 36회 감정평가사 1차 민법 1번 원문을 읽어줘. 파일 경로, 리비전, 경고도 알려줘. 조판은 하지 마.
```

### 의존성 스냅샷 일치 확인 { #consistent-dependency-snapshots }

`kapa_skills` 핀 `b8d9d8d93e59d0a7da29d0fe120177ea9b0d1b02`는 지식 스냅샷 `a023555fd288718a84e592bf463d407b4dd52cfa`의 `deps.lock`과 일치합니다. 깨끗한 설치에서 `version_unresolved`가 나온다면 실제 리비전·변경 상태·잠금 파일 출처의 불일치를 조사하세요. 원본 잠금 파일을 수정하거나 경고를 숨기지 마세요. 고정된 메타데이터도 별도 출처 확인이 필요하며 과거 조문 원문, 법적 정확성, 근거 범위의 완전성을 보장하지 않습니다.

**유지보수자가 핀을 변경할 때:** 작업트리가 아닌 새 지식 커밋의 `deps.lock`에서 `kapa_skills.commit`을 제안된 핀과 비교하고 다른 원본 의존성 매니페스트도 확인하세요. 그 커밋에서 `tests/fixtures/knowledge-deps.lock`을 갱신한 뒤 `uv run --locked --extra test pytest -q tests/test_dependency_pins.py`를 실행하세요. 오프라인 테스트는 테스트 자료와 패키지의 핀을 비교하므로 자료의 출처는 유지보수자가 확인해야 합니다. 새 임시 작업공간에서 설치 및 위 검증을 반복하세요. 설치 도구는 검증을 통과시키기 위해 원본을 수정하지 않습니다.

### 구 4저장소 핀으로 복원 { #restore-legacy-pins }

기본 핀은 `kapa_exam-first-second-shared`(`kapa_exam`, `kapa_skills`, `kapa_knowledge`)입니다. 이전 4저장소 배치(`kapa_edu_1`, `kapa_edu_2`, `kapa_skills`, `kapa_knowledge`)는 저장소의 `restore/legacy-4pin.json`에 그대로 보관되어 있습니다(패키지에는 포함되지 않으므로 저장소 체크아웃 또는 해당 태그에서 받으세요). 설치 도구는 이 파일을 `--pins`로 명시했을 때만 옛 배치를 설치합니다. 다른 배치의 체크아웃은 건드리지 않고, 출력의 `KAPA_LAYOUT=legacy`를 클라이언트 환경에 반영해야 합니다.

```bash
kapa-mcp-setup --workspace "$KAPA_WORKSPACE" --pins restore/legacy-4pin.json
```

`KAPA_LAYOUT` 없이 옛 작업공간을 쓰면 기본값(`kapa_exam-first-second-shared`)이 적용되어 `kapa_exam` 체크아웃이 없다는 취지의 읽기 오류가 납니다. 설치 도구를 다시 실행해 출력된 `KAPA_LAYOUT`을 설정하거나 `KAPA_LAYOUT=legacy`를 직접 지정하세요.

## 업데이트 { #update }

내가 실행한 서버와 작업공간에 쓰는 다른 프로세스를 중지하고 기존 조판 결과와 로컬 변경을 보존하세요. 새 버전이 나오면 그 릴리스가 제공하는 설치 안내를 따르세요. 아래 명령은 **현재 터미널에서 선택한 버전**에 맞게 설치 관리 원본만 동기화합니다. 이 안내의 PyPI 경로는 0.2.1에 포함된 핀을 유지하며 최신 브랜치를 따라가지 않습니다. 클라이언트 등록과 번들은 변경하지 않습니다.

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

HEAD가 요청한 핀과 이미 같아도, 변경 없는 설치 관리 detached HEAD와 일치하는 origin·기존 마커가 필요합니다. [조직 주소 이전](install.md#organization-migration)은 요청한 핀으로 HEAD가 이미 고정된 경우에만 정확한 옛 마커 URL과 옛 origin 또는 수정된 origin을 허용하며, 가져오기나 체크아웃을 하지 않습니다. 수정된 HEAD, 브랜치, 누락·잘못된 마커, 링크, 미추적·무시 파일, 변경을 숨기는 Git 인덱스 플래그는 거부합니다. 마커 쓰기에 실패해 마커가 없는 경우라도 자동 인수하지 않습니다. 개인 체크아웃을 초기화하지 말고 새 작업공간을 사용하세요.

원본 저장소 전체를 하나의 트랜잭션으로 처리하지 않습니다. 네트워크 오류로 일부만 업데이트되거나 덜 받은 저장소가 남을 수 있습니다. 상태를 확인하고 재시도하거나 새 작업공간을 사용하세요. 자동 삭제는 하지 않습니다. 기존 근거 묶음과 조판 계획은 새 리비전에서 유효하지 않을 수 있습니다. 필요하면 묶음을 검증하고 원문을 다시 읽고 새 계획을 만드세요. 경고와 출력 파일은 보존하세요.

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
- **대상 또는 변경 상태 불일치:** 데이터를 보존하고 새 전용 작업공간을 쓰세요. 강제 실행·초기화·정리로 우회하거나 설치 마커를 편집하지 마세요.
- **Git 소유권 오류:** 내 계정이 소유한 작업공간을 쓰세요. 설치 도구는 전역 safe-directory 설정을 변경하지 않습니다.
- **핀 누락 또는 네트워크 오류:** 선택한 커밋과 공개 GitHub 접속을 확인하세요. SHA를 브랜치로 바꾸거나 TLS 검사를 끄지 마세요.
- **Windows의 긴 경로:** 깊게 중첩된 프로필에서 `Git operation failed`가 나면 경로 길이도 확인하세요. 짧은 로컬 프로필 경로를 가진 계정에서 설치를 다시 시작하세요. 기존 복제본을 강제로 초기화하지 마세요.
- **터미널이 멈춘 것처럼 보임:** stdio는 채팅 입력이 아니라 MCP 메시지를 기다립니다. 클라이언트에서 실행하세요. stdout은 프로토콜 전용입니다.
- **TeX·글꼴이 없음:** 조회는 가능합니다. 신뢰할 수 있는 원본의 조판 준비물을 별도로 설치하세요. 글자가 빠진 결과를 성공으로 보지 마세요.
- **HTTP:** 이 설치 안내는 로컬 stdio만 사용합니다. 선택 기능은 [인증된 루프백 안내](https://github.com/kapanet-dev/kapa_mcp/blob/main/examples/private-http.md)를 참고하세요. 숫자 루프백 주소, 유효한 bearer, Host/Origin 검사 및 터널 금지 원칙을 지키세요.

## 문서 유지보수 { #documentation-maintenance }

문서의 직접 의존성 버전은 `requirements-docs.txt`에 고정돼 있고 런타임과 분리돼 있습니다(전이 의존성은 해시로 고정되지 않습니다). 격리 가상환경에 해당 파일을 설치하고 `mkdocs build --strict`를 실행하세요. CI는 PR에서 빌드하며 Pages는 main에서만 배포합니다. 유지보수자는 Pages 소스로 **GitHub Actions**를 선택해야 합니다. Pages는 정적 문서만 게시하며 MCP 서버나 패키지를 게시하지 않습니다.
