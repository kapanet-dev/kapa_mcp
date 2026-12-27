<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# KAPANET-DEV 클라이언트 연결 FAQ

위키 개정 초안 · 2026-12-20 KST 확인 · kapa-mcp 0.3.2 기준 · 게시 승인 보류

이 글은 연결 문제를 진단하는 보조 안내입니다. 설치 명령과 보안 설정은 [클라이언트별 설치 안내](https://kapanet.dev/kapa_mcp/install/)를 따르세요.

## 어떤 버전을 선택하나요?

기본 설치는 PyPI의 `kapa-mcp==0.3.2`입니다. CLI에 등록된 실행 인자에서 버전을 확인하세요. 다른 버전이 보이면 [기존 등록 제거 절차](https://kapanet.dev/kapa_mcp/maintenance/#uninstall)를 먼저 확인하세요. 소스에서 설치할 때만 해당 설치 절차에 따라 리비전을 확인하세요.

## 설치했는데 앱에 kapa가 보이지 않아요

사용하는 앱마다 별도로 등록하세요. Claude Desktop은 로컬 stdio 수동 등록이 기본입니다. Windows에서는 해당 릴리스에 MCPB 번들이 있으면 확장 설치도 가능합니다. 두 방식을 동시에 등록하지 마세요. 앱을 완전히 종료하고 다시 연 뒤 설정에서 수동 등록은 **개발자**, MCPB는 **확장 프로그램**을 확인하세요.

## 목록에 kapa가 있는데도 도구를 쓸 수 없어요

Codex의 `enabled`는 등록 상태입니다. Claude Code에서는 `Connected`를 확인하세요. 두 앱 모두 새 세션에서 `/mcp`로 도구 목록을 확인하세요. 서버가 곧바로 종료되면 클라이언트 설정에 원본용 `KAPA_WORKSPACE`와 별도 출력용 `KAPA_JOBS_DIR`가 모두 지정됐는지 확인하세요.

## 터미널 검사는 통과했는데 앱에서 연결이 안 돼요

[설치 성공 확인](https://kapanet.dev/kapa_mcp/maintenance/#verify-installation)의 터미널 검사는 PyPI 서버를 직접 실행합니다. 앱에 저장된 설정이나 Claude Desktop의 MCPB 번들은 검사하지 않습니다.

- 터미널에서 서버가 시작되지 않으면 [경로와 준비물](https://kapanet.dev/kapa_mcp/install/#choose-a-reviewed-revision)부터 확인하세요.
- 터미널에서 문항까지 읽었는데 앱에 도구가 없다면 앱의 등록 방식과 두 폴더 경로를 확인하세요. MCPB는 [확장 설정](https://kapanet.dev/kapa_mcp/install/#mcpb-desktop-settings)에서 확인하세요. 앱을 다시 열고 새 대화에서 같은 문항을 조회하세요.
- 앱에 도구가 보이지만 문항을 읽지 못하면 [문제 해결](https://kapanet.dev/kapa_mcp/maintenance/#troubleshooting)에서 원본 경로를 확인하세요. 문의할 때 터미널과 앱 각각에서 마지막으로 성공한 단계를 적으세요.

예상 결과는 서버 0.3.2, 도구 22개, 문항 `edu/1/civil_law/36/01`입니다. 예시 문항 ID와 실제 응답의 ID를 비교하세요. 연결 확인에 PDF 생성은 필요하지 않습니다.

## 도구가 보이는데 버전 경고가 뜹니다

`version_unresolved`가 표시되면 `kapa_list_repositories`의 원본별 리비전과 변경 상태를 설치한 버전의 `upstream_pins.json`과 대조하세요. [의존성 확인 안내](https://kapanet.dev/kapa_mcp/maintenance/)에 따라 잠금 파일의 출처도 확인하세요. 경고를 지우려고 원본이나 잠금 파일을 수정하지 마세요.

## 오류를 문의할 때 무엇을 남기나요?

운영체제, 앱과 서버 버전, 등록 방식, 실패 단계, 필요한 오류 문구만 적으세요. 설정 파일과 전체 로그는 첨부하지 마세요. 오류 문구를 복사한 뒤 토큰·인증 헤더·계정명·개인 경로·비공개 자료를 삭제하고 다시 읽어 보세요. 화면을 공유해야 한다면 해당 부분만 잘라 내고 민감한 내용이 남지 않았는지 확인하세요.

예시 — Windows / Claude Desktop / 0.3.2 / 수동 stdio / 재시작 후 도구 0개 / 작업 폴더 설정 오류

위키 콘텐츠의 이용 조건은 저장소와 같은 AGPL-3.0-only입니다.
