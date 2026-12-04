# Flowday 팀 캘린더 실행 안내

기준: develop `4e0c62ad440b3cfbcc85538e578017ff28ae3a04`.
기존 API와 단일 캘린더 모드를 유지하면서 팀 공유와 Google 양방향 동기화를 추가했습니다.

## 사용자 흐름

1. 홈에서 캘린더 이름, 내 이름, 비밀번호(8자 이상)를 입력해 캘린더를 만듭니다.
2. 초대 링크를 복사해 팀원에게 공유합니다. 발급 시점부터 7일 동안 참여할 수 있습니다.
3. 처음 참여하는 사람은 이름과 비밀번호를 정합니다. 같은 이름이면 기존 비밀번호가 필요합니다.
4. 초대가 만료되어도 기존 멤버와 데이터는 유지됩니다. `/?calendar=캘린더UUID` 주소에서 다시 로그인합니다.
5. 팀원 모두 일정 CRUD, 후보 승인·거절, 새 초대 발급을 할 수 있습니다. 역할 차등은 없습니다.
6. PC 왼쪽 아래, 모바일 상단에 팀원별 색상을 표시합니다. 일정에는 등록자 이름/색상을 보존합니다.

같은 브라우저에서 다른 캘린더에 로그인하면 이전 탭은 재로그인 안내를 받습니다. 비밀번호 찾기·계정 삭제·실시간 접속 인원 표시는 이번 범위에 없습니다. 팀원 목록은 현재 접속자가 아니라 가입한 멤버 목록입니다.

## 저장과 인증

- public 스키마에 캘린더·멤버·초대·세션·서비스 토큰·회의 작업을 저장합니다.
- 캘린더마다 PostgreSQL 스키마를 분리해 기존 일정/후보 API와 Google 연결을 유지합니다.
- 비밀번호는 salted scrypt, 세션/초대/서비스 토큰은 SHA-256 해시로 저장합니다.
- 세션은 7일, HttpOnly/SameSite=Lax 쿠키입니다. HTTPS 운영에서는 COOKIE_SECURE=true입니다.
- 요청 헤더 및 서비스별 허용 경로를 검사합니다. 브라우저는 worker 결과 API를 호출할 수 없습니다.
- 회의 메타데이터와 분석 결과는 팀 모드에서 PostgreSQL에 저장됩니다. 녹음은 audio-data 볼륨에 저장됩니다.
- FLOWDAY_WORKSPACES=false는 이전 단일 캘린더 모드 호환용입니다. 공개 환경에는 true를 사용합니다.

## 재현 실행

```bash
python3 scripts/setup_team_env.py
# .env에 GEMINI_API_KEY, LLM_MODEL 설정
# 로컬: COOKIE_SECURE=false / HTTPS: COOKIE_SECURE=true
# 필요 시 FRONTEND_PORT, API_PORT 변경

docker compose up -d --build db api frontend meeting-worker
```

별도 PostgreSQL 테스트 DB를 사용해 테스트합니다. 팀 테스트는 테스트 스키마를 생성하므로 운영 DB에서 실행하지 마세요.

```bash
cd api
LLM_MODE=rule FLOWDAY_WORKSPACES=false python -m pytest -q
cd ../frontend
npm ci
npm test
npm run build
```

## Discord 시연

사용자별 Discord 서버를 선택하는 OAuth UI는 이번 범위가 아닙니다. 운영자가 준비한 한 채널을 한 팀에 연결합니다.

1. 팀 캘린더를 만들고 주소의 calendar UUID를 확인합니다.
2. .env에 DISCORD_BOT_TOKEN, DISCORD_CHANNEL_ID를 설정합니다.
3. setup_team_env.py가 생성한 BOT_API_TOKEN을 API/봇에 전달합니다.
4. API 컨테이너에 환경 설정이 반영된 뒤, 채팅 일정 추출 화면의 **Discord 연동하기**에서 `.env`의 `DISCORD_PAIRING_CODE`를 입력합니다. 다른 팀에 연결되어 있다면 연결 이동 확인이 필요합니다. 기존 팀의 일정·후보는 유지됩니다.
5. 운영자는 버튼 대신 다음 CLI로 연결할 수도 있습니다:

```bash
docker compose exec api python -m app.bind_discord TEAM_UUID
docker compose up -d --build discord-bot
```

봇은 지정 채널의 새 메시지를 감지해 해당 팀의 검토함에 후보를 생성합니다. 승인 전에는 일정으로 등록하지 않습니다. 다른 팀에는 후보가 보이지 않습니다.

## Google 수동 양방향 동기화

- GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI, FRONTEND_URL 필요.
- Google 콘솔에 HTTPS 주소의 `/api/auth/google/callback`을 승인된 리디렉션 URI로 등록하고 테스트 사용자를 허용해야 합니다.
- 각 팀에 Google 계정 하나를 연결합니다. 계정의 기본 캘린더에 있는 일반/종일 일정이 팀 전체에 공유된다는 확인을 받고 동기화합니다. 시연용 계정을 권장합니다.
- 버튼 클릭 시 Google → Flowday 가져오기와 Flowday → Google 보내기를 수행합니다. 추가·수정·삭제를 반영합니다.
- 같은 일정의 동시 수정은 Google 내용을 우선합니다. 변경 중 발생한 ETag 충돌은 덮어쓰지 않고 충돌 건수를 표시합니다.
- 페이지네이션, 반복 요청 중복 방지, 로컬 삭제 표시, 연결 해제 후 재연결 시 기존 매핑 유지가 구현돼 있습니다.
- 반복 일정/반복 인스턴스는 제외 건수로 표시합니다. 자동 백그라운드 동기화는 아닙니다.
- 팀에서 처음 연결한 Google 계정으로만 재연결할 수 있습니다. 다른 계정을 쓰려면 새 캘린더를 만듭니다.
- 외부 응답 실패 시 완료로 표시하지 않습니다. 네트워크 실패 시 일부 Google 작업은 반영됐을 수 있어 재시도 후 상태를 확인합니다.

## 검증 범위

- 백엔드 테스트: 기존 계약 + 초대/인증/팀 분리 + Google 동기화 + Discord 연결 코드와 팀 이동.
- 프론트 16 tests passed, Vite production build 성공.
- Discord 봇 49 tests passed.
- 실제 PostgreSQL로 두 사용자의 같은 일정 공유/동일 권한 수정, 다른 팀 분리, 초대 만료 후 신규 참여 차단 및 기존 사용자 재로그인 검증.
- 실제 브라우저 390px/1440px의 5개 화면: 가로 넘침 없음, 페이지 JavaScript 오류 없음, 세션 새로고침 유지.
- HTTPS에서 인증 전 일정 요청 401, 인증 후 조회 성공, Secure 세션 쿠키 확인.
- 실제 Gemini 자연어 계획 생성: 200 success, 7개 작업. 혼잡 실패 가능성은 남아 있으며 사용자용 오류 안내 추가.
- 실제 Discord gateway 로그인/모델 조회 성공. 합성 메시지를 봇 처리 함수에 직접 전달해 후보 생성 → 팀 검토함 → 승인 → 일정 저장 확인. 새 실제 채팅 메시지의 수신 시연과 구분.
- 기존 한국어 합성 음성 파일 → 실제 Whisper worker → done/전사 있음/일정 1개 확인. 실제 휴대폰 마이크 녹음 품질은 별도 확인 필요.
- Google 자동 테스트는 httpx.MockTransport + 실제 PostgreSQL입니다. 시연 환경에서 실제 OAuth 설정 후 사용자 동작 확인을 받았지만, 모든 실제 계정 CRUD·충돌 상황을 검증한 것은 아닙니다.
- GitHub Actions 결과는 해당 커밋의 실행 기록을 확인하세요. integration-test는 기존 단일 모드 계약을 검사하며 새 팀 모드 API는 backend-test의 추가 테스트가 검사합니다.

## 발표 시연 순서

홈에서 캘린더 생성 → 초대 링크를 휴대폰/다른 브라우저로 열어 참여 → 색상 구분 → 공동 일정 수정 → AI 계획 → 회의 분석 → 지정 Discord 채널 메시지 → 검토함 승인.
Google 설정이 없다면 버튼이 준비 중으로 표시되며 실제 동기화 성공으로 발표하지 않습니다.

HTTPS Quick Tunnel은 임시 접속 경로입니다. PC/WSL/Docker/터널이 켜져 있어야 하며 터널 재시작 시 도메인이 바뀔 수 있습니다. 초대 토큰의 7일 유효기간과 도메인의 유지 여부는 별개입니다.

## 선택: 임시 HTTPS 접속

```bash
docker compose -f docker-compose.yaml -f docker-compose.https.yaml up -d --build
docker compose -f docker-compose.yaml -f docker-compose.https.yaml logs tunnel
```

기본 5개 서비스에 tunnel이 추가되어 6개가 됩니다. 발급 주소를 `.env`의 `FRONTEND_URL`에, 해당 주소 뒤 `/api/auth/google/callback`을 붙인 값을 `GOOGLE_REDIRECT_URI`에 설정합니다. HTTPS에서 `COOKIE_SECURE=true`를 사용합니다.
설정 변경 후 API를 재생성하고 프론트엔드도 재시작하여 API 주소를 다시 확인하게 합니다. Google 콘솔의 승인된 리디렉션 URI도 일치해야 합니다.
일반 재실행에는 이미지를 다시 빌드할 필요가 없지만 소스가 변경되면 `--build`를 사용합니다. Docker Compose V2를 권장하며 구버전 V1은 최신 Docker에서 `ContainerConfig` 오류가 날 수 있습니다.

종료는 같은 Compose 파일 옵션으로 `stop`을 실행합니다. `down -v`는 DB·음성 볼륨을 삭제하므로 기존 데이터를 보존할 때 사용하지 마세요.

기존 단일 캘린더 데이터는 public 스키마에 유지됩니다. 팀 모드 전환 시 새 팀에 자동 복사하지 않으며, 이전 동작을 확인하려면 `FLOWDAY_WORKSPACES=false`로 실행합니다.
