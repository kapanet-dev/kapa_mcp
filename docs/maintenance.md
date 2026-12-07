<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 연결 확인·업데이트·제거 { #verify-and-maintain }

[설치](install.md) 직후에는 등록 목록에 이름이 있는지만 보지 말고, **도구 18개 발견 → 실제 기출문항 읽기**까지 확인하세요. 사용을 중단하려면 [제거](#uninstall)로 이동하세요.

## 설치 성공 확인 { #verify-installation }

1. **등록 확인:** Claude Code의 `claude mcp list`, Codex의 `codex mcp list`에서 `kapa`를 찾으세요. Claude Code의 등록은 설치한 프로젝트 안에서 확인하세요. Desktop은 완전히 종료 후 다시 열고 확장 또는 로컬 서버 목록에서 확인하세요.
2. **연결 확인:** Claude Code와 Codex 세션에서는 `/mcp`, Desktop에서는 서버 상태나 도구 목록을 확인하세요. 초기화에 성공하고 `kapa_list_repositories`, `kapa_route_task`, `kapa_read_question`을 포함한 KAPA 도구 **18개**가 발견되어야 합니다. 터미널의 등록 목록만으로는 MCP 연결 성공을 알 수 없습니다.
3. **원본 확인:** `kapa_list_repositories()`를 호출하여 저장소 네 곳의 리비전을 설치 버전의 `upstream_pins.json`([rc.2](https://github.com/kapanet-dev/kapa_mcp/blob/1c3ad0ec5d8152b7955eef519de353682becf361/src/kapa_mcp/upstream_pins.json) · [rc.1 보관](https://github.com/kapanet-dev/kapa_mcp/blob/b482319bb02fd1d92879e1f8f83963ec160cba02/src/kapa_mcp/upstream_pins.json))과 비교하고 `dirty` 및 모든 경고를 확인하세요. `kapa_route_task`에 읽기 전용 조사 업무를 주고 반환된 시작 문서도 읽어보세요.
4. **실제 기출 조회:** 새 세션에서 아래 요청을 보내세요. 조판이나 파일 생성은 필요하지 않습니다.

   ```text
   KAPA의 kapa_read_question 도구에 question_id="edu/1/civil_law/36/01"을 전달해
   36회 감정평가사 1차 민법 1번 원문을 읽어줘. 도구 결과의 경로, 리비전, 경고도 알려줘.
   ```

   예상 결과의 일부입니다(생략된 필드가 있습니다). `content`에 실제 문항 원문이 들어오는지, `head_verified`와 `dirty`, `warnings`도 함께 확인하세요.

   ```json
   {
     "id": "edu/1/civil_law/36/01",
     "repo": "kapa_edu_1",
     "path": "civil_law/36/01.tex",
     "revision": "48dccdd83fe017927c58c3f57e0dde0e23225ae8"
   }
   ```

SDK나 오프라인 프로토콜 검증은 실제 호스트 앱의 설치·업데이트·제거 시험이 아닙니다. 조회 성공도 법적 정확성이나 공식 정답을 보증하지 않습니다.

### 의존성 스냅샷 일치 확인 { #consistent-dependency-snapshots }

`kapa_skills` 핀 `b8d9d8d93e59d0a7da29d0fe120177ea9b0d1b02`는 지식 스냅샷 `a023555fd288718a84e592bf463d407b4dd52cfa`의 `deps.lock`과 일치합니다. 깨끗한 설치에서 `version_unresolved`가 나온다면 실제 리비전·변경 상태·잠금 파일 출처의 불일치를 조사하세요. 원본 잠금 파일을 수정하거나 경고를 숨기지 마세요. 고정된 메타데이터도 별도 출처 확인이 필요하며 과거 조문 원문, 법적 정확성, 근거 범위의 완전성을 보장하지 않습니다.

**유지보수자가 핀을 변경할 때:** 작업트리가 아닌 새 지식 커밋의 `deps.lock`에서 `kapa_skills.commit`을 제안된 핀과 비교하고 다른 원본 의존성 매니페스트도 확인하세요. 그 커밋에서 `tests/fixtures/knowledge-deps.lock`을 갱신한 뒤 `uv run --locked --extra test pytest -q tests/test_dependency_pins.py`를 실행하세요. 오프라인 테스트는 테스트 자료와 패키지의 핀을 비교하므로 자료의 출처는 유지보수자가 확인해야 합니다. 새 임시 작업공간에서 설치 및 위 검증을 반복하세요. 설치 도구는 검증을 통과시키기 위해 원본을 수정하지 않습니다.

커밋하지 않은 로컬 체크아웃으로 종단 간 검사를 할 때는 낡은 패키지 데이터가 든 캐시를 건너뛰세요: `uv --no-cache tool run --from . kapa-mcp-setup --workspace <NEW_TEMP_DIR>`. 실제 클라이언트에 테스트 작업공간을 등록하지 마세요.

## 업데이트 { #update }

내가 실행한 서버와 작업공간에 쓰는 다른 프로세스를 먼저 중지하고 기존 조판 결과와 로컬 변경을 보존하세요. 검토된 새 커밋과 원본 핀을 확인한 다음 기존 전용 작업공간에 `--update`를 명시적으로 실행합니다. `--update`는 **새 버전에 고정된 핀**으로 옮기며 최신 브랜치를 따라가거나 `git pull`을 하지 않습니다.

PowerShell(설치 때 사용한 `$workspace`를 설정하고 새 커밋을 입력):

```powershell
$ref = 'NEW_REVIEWED_TAG_OR_FULL_COMMIT'
$package = "git+https://github.com/kapanet-dev/kapa_mcp@$ref"
uvx --from $package kapa-mcp-setup --workspace $workspace --update
if ($LASTEXITCODE -ne 0) { throw 'Update failed; inspect before restarting' }
```

macOS/Linux(설치 때 사용한 `workspace`를 설정하고 새 커밋을 입력):

```sh
ref='NEW_REVIEWED_TAG_OR_FULL_COMMIT'
package="git+https://github.com/kapanet-dev/kapa_mcp@$ref"
uvx --from "$package" kapa-mcp-setup --workspace "$workspace" --update || exit 1
```

성공하면 `# Snapshots installed.`로 시작하는 문구가 표시됩니다. CLI 또는 수동 stdio 설치라면 클라이언트 실행 명령의 참조도 새 커밋으로 바꾼 뒤 재시작하고 [설치를 확인](#verify-installation)하세요. 위 명령은 원본 작업공간만 업데이트하며 확장이나 클라이언트 설정을 변경하지 않습니다. MCPB로 설치했다면 새 릴리스의 번들과 일치하는 커밋·해시를 사용하세요. 실제 Desktop 확장 업데이트는 **미시험**입니다.

HEAD가 요청한 핀과 이미 같아도, 변경 없는 설치 관리 detached HEAD와 일치하는 origin·기존 마커가 필요합니다. [조직 주소 이전](install.md#organization-migration)은 요청한 핀으로 HEAD가 이미 고정된 경우에만 정확한 옛 마커 URL과 옛 origin 또는 수정된 origin을 허용하며, 가져오기나 체크아웃을 하지 않습니다. 수정된 HEAD, 브랜치, 누락·잘못된 마커, 링크, 미추적·무시 파일, 변경을 숨기는 Git 인덱스 플래그는 거부합니다. 마커 쓰기에 실패해 마커가 없는 경우라도 자동 인수하지 않습니다. 개인 체크아웃을 초기화하지 말고 새 작업공간을 사용하세요.

원본 네 곳을 하나의 트랜잭션으로 처리하지 않습니다. 네트워크 오류로 일부만 업데이트되거나 덜 받은 저장소가 남을 수 있습니다. 상태를 확인하고 재시도하거나 새 작업공간을 사용하세요. 자동 삭제는 하지 않습니다. 기존 근거 묶음과 조판 계획은 새 리비전에서 유효하지 않을 수 있습니다. 필요하면 묶음을 검증하고 원문을 다시 읽고 새 계획을 만드세요. 경고와 출력 파일은 보존하세요.

## 제거 { #uninstall }

내가 실행한 서버와 클라이언트를 중지한 뒤, 설치한 방식에 맞춰 KAPA 등록만 제거하세요. 실제 호스트에서 제거 절차는 **미시험**입니다.

| 설치 방식 | 제거 방법 |
|---|---|
| Claude Desktop MCPB | **설정 → 확장 프로그램**에서 KAPA 확장만 제거하세요. |
| Claude Desktop 수동 설정 | 설정 파일에서 `mcpServers.kapa` 항목만 삭제하세요. |
| Claude Code | 등록했던 프로젝트에서 `claude mcp remove kapa --scope local`을 실행하세요. |
| Codex CLI | `codex mcp remove kapa`를 실행하세요. |
| Codex TOML | `[mcp_servers.kapa]` 및 `[mcp_servers.kapa.env]` 섹션만 제거하세요. |

클라이언트를 다시 열고 등록 목록과 세션 도구 목록에 `kapa`가 없는지 확인하세요. `uvx`는 도구를 영구 설치하는 대신 캐시하므로 등록을 없애면 서버 자동 실행이 멈춥니다. 작업공간과 출력은 자동으로 지워지지 않습니다. 보관하거나, 필요한 근거 파일과 PDF를 백업한 뒤 전용 디렉터리만 직접 삭제하세요.

## 문제 해결 { #troubleshooting }

- **실행 파일을 찾을 수 없음:** PATH에서 Git과 uvx를 확인하세요. GUI에는 실행 파일의 절대 경로를 사용하고 재시작하세요.
- **환경 변수 또는 설정 오류:** 두 디렉터리의 절대 경로를 클라이언트 설정에 넣으세요. 터미널에서 내보낸 변수는 GUI에 전달되지 않을 수 있습니다.
- **잘못된 출력 경로:** 원본 저장소 밖의 `workspace/_kapa_jobs`를 사용하세요. 심볼릭 링크·Windows 정션·리디렉션된 디렉터리는 거부합니다.
- **대상 또는 변경 상태 불일치:** 데이터를 보존하고 새 전용 작업공간을 쓰세요. 강제 실행·초기화·정리로 우회하거나 설치 마커를 편집하지 마세요.
- **Git 소유권 오류:** 내 계정이 소유한 작업공간을 쓰세요. 설치 도구는 전역 safe-directory 설정을 변경하지 않습니다.
- **핀 누락 또는 네트워크 오류:** 선택한 커밋과 공개 GitHub 접속을 확인하세요. SHA를 브랜치로 바꾸거나 TLS 검사를 끄지 마세요.
- **터미널이 멈춘 것처럼 보임:** stdio는 채팅 입력이 아니라 MCP 메시지를 기다립니다. 클라이언트에서 실행하세요. stdout은 프로토콜 전용입니다.
- **TeX·글꼴이 없음:** 조회는 가능합니다. 신뢰할 수 있는 원본의 조판 준비물을 별도로 설치하세요. 글자가 빠진 결과를 성공으로 보지 마세요.
- **HTTP:** 이 설치 안내는 로컬 stdio만 사용합니다. 선택 기능은 [인증된 루프백 안내](https://github.com/kapanet-dev/kapa_mcp/blob/main/examples/private-http.md)를 참고하세요. 숫자 루프백 주소, 유효한 bearer, Host/Origin 검사 및 터널 금지 원칙을 지키세요.

## 문서 유지보수 { #documentation-maintenance }

문서의 직접 의존성 버전은 `requirements-docs.txt`에 고정돼 있고 런타임과 분리돼 있습니다(전이 의존성은 해시로 고정되지 않습니다). 격리 가상환경에 해당 파일을 설치하고 `mkdocs build --strict`를 실행하세요. CI는 PR에서 빌드하며 Pages는 main에서만 배포합니다. 유지보수자는 Pages 소스로 **GitHub Actions**를 선택해야 합니다. Pages는 정적 문서만 게시하며 MCP 서버나 패키지를 게시하지 않습니다.
