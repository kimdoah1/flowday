# 시연용 Discord 연결 버튼

새 캘린더를 만든 뒤 ‘채팅 일정 추출 → Discord 연동하기’에서 연결 코드를 입력한다.
연결 이동 안내를 확인하면 서버에 설정된 하나의 봇이 현재 팀으로 연결된다.
이후 메시지의 후보만 새 팀으로 들어오며 기존 팀의 일정·후보는 유지된다.

운영자는 API 환경에 `DISCORD_PAIRING_CODE`와 기존 `BOT_API_TOKEN`을 설정한다.
봇 토큰을 브라우저에 전달하지 않는다. 연결 코드는 저장소에 커밋하지 않는다.
기존 `DISCORD_BOT_TOKEN`, `DISCORD_CHANNEL_ID` 설정 및 봇 실행도 필요하다.

새 API: `POST /api/workspaces/discord/connect`
요청: `pairing_code`, `confirm_transfer`. 로그인과 기존 CSRF 방어 헤더가 필요하다.
잘못된 코드 403, 이동 확인 누락 409, 서버 미설정 503을 반환한다.
`GET /api/workspaces/me`에서 연결 여부와 연결 기능 사용 가능 여부를 조회한다.

이는 Discord OAuth로 임의 서버를 선택하는 기능이 아니라 운영자가 준비한 채널의 연결 팀을 바꾸는 시연 기능이다.
여러 팀의 동시 Discord 연결은 추가 구현이 필요하다.

회귀 테스트는 별도 PostgreSQL에서 연결 코드, 이동 확인, 봇 권한, 새 후보의 팀 분리 및 기존 데이터 보존을 검증한다.
