// 회의 바로 녹음하기 테스트 (담당: 정혁)
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  MAX_UPLOAD_BYTES, buildRecordingFile, extensionForMime, formatDuration,
  micErrorMessage, pickMimeType, recordingBlocker, recordingFileName,
} from '../src/utils/recording.js';

test('지원되는 형식 중 webm(opus)을 먼저 고르고, 사파리는 mp4를 고른다', () => {
  assert.equal(pickMimeType(() => true), 'audio/webm;codecs=opus');
  assert.equal(pickMimeType(type => type === 'audio/mp4'), 'audio/mp4');
  assert.equal(pickMimeType(() => false), '');
  assert.equal(pickMimeType(undefined), '');
});

test('파일 확장자는 서버가 받는 형식으로 정한다', () => {
  assert.equal(extensionForMime('audio/webm;codecs=opus'), 'webm');
  assert.equal(extensionForMime('audio/mp4'), 'm4a');
  assert.equal(extensionForMime('audio/ogg;codecs=opus'), 'ogg');
  assert.equal(extensionForMime(''), 'webm');
});

test('녹음 시간 표시', () => {
  assert.equal(formatDuration(0), '00:00');
  assert.equal(formatDuration(42.7), '00:42');
  assert.equal(formatDuration(605), '10:05');
  assert.equal(formatDuration(3725), '1:02:05');
  assert.equal(formatDuration(-3), '00:00');
});

test('파일 이름에 녹음 시각과 확장자가 들어간다', () => {
  assert.equal(recordingFileName(new Date(2026, 11, 1, 9, 5), 'audio/mp4'), '회의녹음-20261201-0905.m4a');
});

test('https 가 아니거나 녹음 기능이 없으면 이유를 알려 준다', () => {
  const ok = { isSecureContext: true, mediaDevices: { getUserMedia() {} }, MediaRecorder: function () {} };
  assert.equal(recordingBlocker(ok), null);
  assert.equal(recordingBlocker({ ...ok, isSecureContext: false }), 'insecure');
  assert.equal(recordingBlocker({ ...ok, mediaDevices: undefined }), 'unsupported');
  assert.equal(recordingBlocker({ ...ok, MediaRecorder: undefined }), 'unsupported');
  assert.equal(recordingBlocker(undefined), 'unsupported');
});

test('마이크 오류마다 안내 문구가 다르다', () => {
  assert.match(micErrorMessage({ name: 'NotAllowedError' }), /권한/);
  assert.match(micErrorMessage({ name: 'NotFoundError' }), /마이크를 찾지/);
  assert.match(micErrorMessage({ name: 'NotReadableError' }), /다른 프로그램/);
  assert.match(micErrorMessage(null), /다시 시도/);
});

test('녹음 조각을 업로드용 파일로 만든다', () => {
  const chunks = [new Blob(['abc']), new Blob(['de'])];
  const { file, error } = buildRecordingFile(chunks, 'audio/webm;codecs=opus', new Date(2026, 11, 1, 14, 30));
  assert.equal(error, undefined);
  assert.equal(file.name, '회의녹음-20261201-1430.webm');
  assert.equal(file.type, 'audio/webm');
  assert.equal(file.size, 5);
});

test('빈 녹음이나 50MB 초과 녹음은 올리지 않는다', () => {
  assert.match(buildRecordingFile([], 'audio/webm').error, /소리가 없/);
  const huge = { size: MAX_UPLOAD_BYTES + 1 };
  assert.match(buildRecordingFile([huge], 'audio/webm').error, /50MB/);
});

test('회의 화면에 녹음 영역이 보이고 기존 입력도 남아 있다', async () => {
  const { createServer } = await import('vite');
  const React = (await import('react')).default;
  const { renderToString } = await import('react-dom/server');
  const vite = await createServer({ server: { middlewareMode: true, hmr: false, ws: false }, appType: 'custom', logLevel: 'error' });
  try {
    const { default: MeetingPage } = await vite.ssrLoadModule('/src/pages/MeetingPage.jsx');
    const html = renderToString(React.createElement(MeetingPage, { onNavigate() {} }));
    for (const label of ['바로 녹음하기', '녹음 시작', '회의 내용 텍스트', '회의 파일', '요약 및 일정 추출']) {
      assert.ok(html.includes(label), label);
    }
    assert.ok(!html.includes('undefined'));
  } finally { await vite.close(); }
});
