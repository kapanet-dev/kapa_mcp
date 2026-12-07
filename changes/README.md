<!-- SPDX-License-Identifier: AGPL-3.0-only -->
# 변경 기록 조각

PR에서는 `CHANGELOG.md`를 직접 고치지 말고 `changes/<slug>.md`를 추가합니다.
`<slug>`는 영문 소문자나 숫자로 시작하며, 소문자·숫자·`.`·`_`·`-`만 사용합니다(최대 80자).
UTF-8·LF로 작성하고 각 항목을 `- `로 시작합니다. 이어지는 줄은 공백 두 칸으로 들여쓰고 빈 줄은 넣지 않습니다.

저장소 루트에서 `python tools/changelog_fragments.py --check`로 검사하고 `--preview`로 파일명 순서의 변경 내용을 확인합니다.
릴리스 때 `python tools/changelog_fragments.py --collect`를 실행하면 `Unreleased` 목록 끝에 추가되고 조각 파일이 삭제됩니다. 버전 제목은 기존 릴리스 절차에서 정합니다.
