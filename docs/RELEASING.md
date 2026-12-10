<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 관리자 릴리스 체크리스트

배포는 유지관리자의 명시적인 릴리스 작업이다. 패키지와 MCPB에 원본 데이터나
자격증명을 넣지 않으며, 설치된 MCP 서버는 계속 로컬 전용으로 실행된다.

## 한 번만 설정

1. GitHub 저장소 **Settings → Environments**에서 `pypi`와 `testpypi`를 각각
   생성한다. 두 환경 모두 승인된 릴리스 태그만 배포하도록 제한한다(Deployment
   branches and tags → Selected branches and tags → Tag 규칙 `v*`, 브랜치 허용
   없음). 가능하면 `pypi`에 필수 검토자를 지정하고 자기 승인과 관리자 우회를
   차단한다. `testpypi`도 팀의 승인 정책에 맞춰 검토자 규칙을 설정한다. 저장소
   태그 규칙으로 `v*` 태그의 생성·변경·삭제도 승인된 유지관리자로 제한한다.
2. PyPI에 프로젝트가 없으면 [Pending Publisher](https://pypi.org/manage/account/publishing/),
   이미 있으면 프로젝트 설정의 [Trusted Publisher](https://docs.pypi.org/trusted-publishers/adding-a-publisher/)에
   GitHub Actions 게시자를 추가한다. TestPyPI에서 리허설하려면
   [TestPyPI에도 별도로 등록](https://test.pypi.org/manage/account/publishing/)한다.

   | 항목 | PyPI | TestPyPI |
   | --- | --- | --- |
   | 프로젝트 이름 | `kapa-mcp` | `kapa-mcp` |
   | GitHub 소유자 | `kapanet-dev` | `kapanet-dev` |
   | 저장소 이름 | `kapa_mcp` | `kapa_mcp` |
   | 워크플로 파일명 | `publish-pypi.yml` | `publish-pypi.yml` |
   | GitHub 환경 이름 | `pypi` | `testpypi` |

   프로젝트 이름이 이미 다른 계정에 속해 있다면 그 이름으로 게시할 수 있는지 먼저
   확인한다. PyPI API 토큰이나 Registry PAT는 등록하지 않는다.
3. MCP Registry는 GitHub OIDC로 `io.github.kapanet-dev/kapa-mcp`에 게시한다.
   README의 `mcp-name:` 주석이 PyPI 설명에 포함되어야 한다. PyPI 게시 및 번들 확인을
   마친 뒤에만 Registry 등록이 실행되며, TestPyPI 리허설은 등록하지 않는다.

## 버전마다 확인

- [ ] 릴리스 커밋의 `pyproject.toml`, `uv.lock`, `manifest.json`, `server.json` 버전을
  맞춘다. 태그는 `vX.Y.Z` 또는 `vX.Y.Z-rc.N`이다. RC라면 Python 버전과
  `server.json`의 `pypi` 패키지 버전은 `X.Y.ZrcN`, MCPB 매니페스트와 서버 Registry
  버전은 `X.Y.Z-rc.N`이다. `uv lock` 후 변경을 검토한다.
- [ ] `python tools/changelog_fragments.py --collect`로 변경 이력을 정리한다.
- [ ] 테스트, 엄격한 문서 빌드, workflow lint를 실행한다. `uv build` 결과의 sdist와
  wheel을 확인하고 소스 체크아웃 밖에서 wheel의 stdio 초기화를 검사한다.
- [ ] 필요하면 **Publish Python distributions** 워크플로를 해당 태그 ref에서 수동
  실행하고 `target: testpypi`를 선택한다. 환경 승인 후 TestPyPI에만 게시된다.
- [ ] 해당 릴리스 커밋에서 `python -I -B scripts/build_mcpb.py --tag vX.Y.Z --output dist/bundle`
  (RC는 실제 태그로 교체)를 실행한다. MCPB 자동 릴리스 워크플로는 여전히 비활성이다.
  초안 GitHub Release에 빌더가 만든 `.mcpb`, `.sha256`, `server.json`을 첨부한다.
  기존 파일명·해시를 새 릴리스에 재사용하지 않는다. 저장소 루트의 `server.json`은
  빌드 템플릿이므로 게시하지 않는다.
- [ ] 검토된 태그로 GitHub Release를 게시하고 `pypi` 환경 승인을 확인한다. 성공한
  프로덕션 PyPI 실행만 **Publish to MCP Registry**를 시작한다. 후속 작업은 동일한
  커밋에서 생성한 번들과 공개 릴리스 첨부 파일이 바이트 단위로 일치해야 OIDC 게시를
  진행한다. PyPI 전파 지연이나 누락된 첨부는 원인을 해결한 다음 Registry 실행만
  재실행한다. 이미 업로드된 PyPI 배포본은 덮어쓰지 않는다.
- [ ] PyPI의 버전, Registry의 버전과 설치 메타데이터, 릴리스 번들 SHA-256을 확인한다.

공식 문서: [PyPI Pending Publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/),
[MCP Registry GitHub OIDC](https://modelcontextprotocol.io/registry/github-actions),
[Registry 패키지 형식과 소유권 검증](https://modelcontextprotocol.io/registry/package-types),
[`server.json` 스키마](https://static.modelcontextprotocol.io/schemas/2025-12-11/server.schema.json).

## 업데이트 후보 (staging만, production 차단)

관리자는 `v*` 보호 태그와 `candidate-staging` 환경의 태그 제한·승인을 먼저 설정한다. 설정이 확인되지 않으면 실행하지 않는다. 태그에서 **Stage update candidate**를 수동 실행한다. Linux x86-64/Python 3.12/stdio SDK 하나를 시험한다. B는 해당 태그에서 한 번 빌드한 wheel이다. A(롤백 기준)는 `kapa_exam` 3저장소 배치로 이미 게시된 이전 릴리스로, `tools/stage_candidate.py`의 `BASELINE`(버전·태그 커밋·PyPI wheel URL·SHA-256)에 지정한다. 그런 릴리스가 아직 없으므로 현재 `BASELINE = None`이며 B만 준비하고 B만 실제 로컬 stdio 클라이언트로 확인한다. `BASELINE`을 지정하면 A는 고정 SHA-256의 PyPI wheel과 그 커밋의 의존성 lock을 쓰고 A→B→A를 확인한다. 각 슬롯은 세 Git bundle(`kapa_exam`, `kapa_skills`, `kapa_knowledge`)과 적용 플랫폼의 잠금 의존 wheel들을 저장한다. 이 결과는 호스트별 U4 승인을 대신하지 않는다.

### 보호 설정과 운영 순서

- 사람이 PyPI Owner 권한과 기존 `publish-pypi.yml`/`pypi` Trusted Publisher를 확인한다. U4 workflow와 승인 체계가 준비되기 전에는 **PyPI 환경에서 모든 production 배포를 차단**한다. 이미 옛 게시 코드가 있는 `v0.2.1` 등 과거 태그의 재실행도 환경에서 거절해야 한다. 이후 `v*` 중 검증된 신규 태그만 허용한다. 기존 태그를 바꾸지 않는다.
- GitHub admin: MCP `v*`·허브 `sync-*` 생성/변경/삭제 ruleset, immutable releases, `candidate-staging`과 `candidate-approval`의 `v*` tag-only 제한, Pages 소스 Actions·보호 main 배포·이전 workflow 재실행 차단을 설정한다. 보호 환경 reviewer는 `kapanet-dev`, wait timer 적용, 가능한 경우 관리자 우회 금지. 이 프로젝트에는 별도 사람 계정이 없다. 독립 모델 리뷰와 Codex 리뷰를 PR에 남기지만 동일 계정 장악 시 승인·설정을 함께 변조할 수 있다.
- 후보 `v0.3.0`은 새 태그에서만 빌드한다. producer `tools/comparisons.py --check`를 고정 커밋에서 수행한다. 네트워크 namespace 생성 또는 격리 확인 실패 시 리허설은 중단한다. 실제 부트스트랩은 후속 PR에서 추가한다.
- 관리자가 새 태그의 **draft**를 만들고 Registry용 기존 MCPB·sidecar·server.json을 준비한다. 보호 환경 `candidate-approval`의 `APPROVED_HANDOFF` JSON은 `candidate`(repo, workflow, tag, commit, run, attempt, artifact_id, artifact_sha256), `u4`(commit, run, attempt, artifact_id, artifact_sha256), `release_id`, 검토한 `row`, 원본 `evidence.json`의 `evidence_sha256`을 갖는다. 후보/증거 자신에서 승인값을 복사해 자동 승인하지 않는다. 향후 보호된 `update-u4.yml`이 같은 후보를 시험하여 `u4-<run>-<attempt>` zip에 `evidence.json` 하나를 넣어야 한다. 그 전에는 production을 열지 않는다.
- **Attach approved candidate**는 GitHub API에서 두 실행의 성공·시도·소유권과 다운로드 digest를 독립 확인한 후 승인된 draft에만 기존 바이트를 붙인다. 실패 시 draft를 공개하지 않는다. 같은 이름의 다른 자산을 덮어쓰지 않는다. 사람이 draft를 공개하면 `release.published`가 같은 검사를 다시 하고 **불변 Release**의 파일 digest를 확인한 뒤 B wheel만 원래 이름으로 PyPI OIDC job에 넘긴다. Registry는 종전의 publish 성공·MCPB 비교가 필요하다. TestPyPI는 별도 수동 경로다. 로컬 시험은 가짜 API만 쓰며 어떤 원격 Release나 PyPI도 수정하지 않는다.

> **비공식 프로젝트입니다.** 한국산업인력공단(Q-Net), 국토교통부, 한국감정평가사협회와 무관하며, 이들 기관의 승인·후원을 받지 않았습니다. 공식 정답·법령 해석·감정평가 결과를 보증하지 않으니 중요한 판단은 원문과 공식 자료로 확인하세요.
>
> *Unofficial project — not affiliated with or endorsed by HRDK (Q-Net), the Ministry of Land, Infrastructure and Transport (MOLIT), or the Korea Association of Property Appraisers.*
