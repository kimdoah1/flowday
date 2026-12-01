// 회의 녹음 도우미 (담당: 정혁)
// 브라우저 기본 MediaRecorder 로 녹음한 결과를 서버가 받는 파일 형식으로 맞춘다.
// 서버 허용 확장자: .txt .mp3 .m4a .wav .webm .ogg / 최대 50MB

export const MAX_UPLOAD_BYTES = 50 * 1024 * 1024;
export const MAX_RECORD_SECONDS = 60 * 60; // 1시간이 지나면 자동으로 정지

// 크롬·엣지·파이어폭스는 webm, 사파리(아이폰)는 mp4 를 쓴다.
const MIME_CANDIDATES = [
  'audio/webm;codecs=opus',
  'audio/webm',
  'audio/mp4',
  'audio/ogg;codecs=opus',
  'audio/ogg',
];

// isTypeSupported: MediaRecorder.isTypeSupported 를 넘긴다. 없으면 브라우저 기본값('') 사용.
export function pickMimeType(isTypeSupported) {
  if (typeof isTypeSupported !== 'function') return '';
  return MIME_CANDIDATES.find(type => isTypeSupported(type)) || '';
}

export function extensionForMime(mime) {
  const type = (mime || '').toLowerCase();
  if (type.includes('mp4') || type.includes('aac') || type.includes('m4a')) return 'm4a';
  if (type.includes('ogg')) return 'ogg';
  if (type.includes('wav')) return 'wav';
  if (type.includes('mpeg') || type.includes('mp3')) return 'mp3';
  return 'webm';
}

export function formatDuration(totalSeconds) {
  const s = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const hours = Math.floor(s / 3600);
  const mm = String(Math.floor((s % 3600) / 60)).padStart(2, '0');
  const ss = String(s % 60).padStart(2, '0');
  return hours ? `${hours}:${mm}:${ss}` : `${mm}:${ss}`;
}

export function recordingFileName(date, mime) {
  const pad = n => String(n).padStart(2, '0');
  const stamp = `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}-${pad(date.getHours())}${pad(date.getMinutes())}`;
  return `회의녹음-${stamp}.${extensionForMime(mime)}`;
}

// 녹음이 불가능한 이유를 돌려준다. 가능하면 null.
// env: { isSecureContext, mediaDevices, MediaRecorder } (보통 window 와 navigator 에서 꺼낸 값)
export function recordingBlocker(env) {
  if (!env) return 'unsupported';
  if (env.isSecureContext === false) return 'insecure';
  if (!env.mediaDevices || typeof env.mediaDevices.getUserMedia !== 'function') return 'unsupported';
  if (typeof env.MediaRecorder !== 'function') return 'unsupported';
  return null;
}

export const BLOCKER_MESSAGE = {
  insecure: '브라우저 녹음은 https 주소나 localhost 에서만 됩니다. 녹음 앱으로 녹음한 뒤 파일을 올려 주세요.',
  unsupported: '이 브라우저는 녹음을 지원하지 않습니다. 녹음 앱으로 녹음한 뒤 파일을 올려 주세요.',
};

export function micErrorMessage(error) {
  switch (error?.name) {
    case 'NotAllowedError':
    case 'SecurityError':
      return '마이크 권한이 거부되었습니다. 주소창의 권한 설정에서 마이크를 허용해 주세요.';
    case 'NotFoundError':
    case 'OverconstrainedError':
      return '사용할 수 있는 마이크를 찾지 못했습니다.';
    case 'NotReadableError':
      return '다른 프로그램이 마이크를 쓰고 있어 녹음을 시작할 수 없습니다.';
    default:
      return '녹음을 시작하지 못했습니다. 다시 시도해 주세요.';
  }
}

// 녹음 조각들을 서버에 올릴 File 로 만든다. 비었거나 너무 크면 error 를 돌려준다.
export function buildRecordingFile(chunks, mime, now = new Date()) {
  const type = (mime || 'audio/webm').split(';')[0];
  const size = chunks.reduce((sum, chunk) => sum + (chunk?.size || 0), 0);
  if (!size) return { error: '녹음된 소리가 없습니다. 다시 녹음해 주세요.' };
  if (size > MAX_UPLOAD_BYTES) return { error: '녹음 파일이 50MB를 넘습니다. 더 짧게 나눠서 녹음해 주세요.' };
  return { file: new File(chunks, recordingFileName(now, type), { type }) };
}
