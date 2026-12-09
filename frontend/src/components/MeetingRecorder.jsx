// 회의록 분석 화면의 "바로 녹음하기" 영역 (담당: 정혁)
// 녹음이 끝나면 onRecorded(File) 로 넘기고, 회의 화면은 그 파일을 기존 업로드 흐름으로 분석한다.
import React, { useEffect, useRef, useState } from 'react';
import {
  BLOCKER_MESSAGE, MAX_RECORD_SECONDS, buildRecordingFile, formatDuration,
  micErrorMessage, pickMimeType, recordingBlocker,
} from '../utils/recording';

const BAR_COUNT = 24;
const emptyLevels = () => Array(BAR_COUNT).fill(0);

export default function MeetingRecorder({ onRecorded, disabled = false }) {
  // idle(대기) → recording(녹음 중) → recorded(완료) / error
  const [status, setStatus] = useState('idle');
  const [seconds, setSeconds] = useState(0);
  const [levels, setLevels] = useState(emptyLevels);
  const [message, setMessage] = useState('');
  const [blocker, setBlocker] = useState(null);
  const [recording, setRecording] = useState(null); // { file, url, seconds }

  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const tickRef = useRef(null);
  const audioCtxRef = useRef(null);
  const startedAtRef = useRef(0);
  const urlRef = useRef(null);

  // 서버 렌더링(테스트)에서도 안전하도록 브라우저 기능 확인은 화면에 붙은 뒤에 한다.
  useEffect(() => {
    setBlocker(recordingBlocker({
      isSecureContext: window.isSecureContext,
      mediaDevices: navigator.mediaDevices,
      MediaRecorder: window.MediaRecorder,
    }));
    return () => {
      cleanupStream();
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        recorderRef.current.onstop = null;
        recorderRef.current.stop();
      }
      if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    };
  }, []);

  function cleanupStream() {
    clearInterval(tickRef.current);
    tickRef.current = null;
    streamRef.current?.getTracks().forEach(track => track.stop());
    streamRef.current = null;
    audioCtxRef.current?.close().catch(() => {});
    audioCtxRef.current = null;
  }

  function clearRecording() {
    if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    urlRef.current = null;
    setRecording(null);
    onRecorded?.(null);
  }

  // 소리 크기 막대: 실패해도 녹음에는 영향이 없게 따로 처리한다.
  function startLevelMeter(stream) {
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return null;
      const ctx = new Ctx();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 512;
      ctx.createMediaStreamSource(stream).connect(analyser);
      audioCtxRef.current = ctx;
      const data = new Uint8Array(analyser.fftSize);
      return () => {
        analyser.getByteTimeDomainData(data);
        let peak = 0;
        for (const v of data) peak = Math.max(peak, Math.abs(v - 128));
        return Math.min(1, peak / 64);
      };
    } catch {
      return null;
    }
  }

  async function start() {
    if (blocker || disabled) return;
    setMessage('');
    clearRecording();
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      setStatus('error');
      setMessage(micErrorMessage(err));
      return;
    }
    streamRef.current = stream;
    const mimeType = pickMimeType(window.MediaRecorder.isTypeSupported?.bind(window.MediaRecorder));
    let recorder;
    try {
      recorder = new window.MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    } catch {
      cleanupStream();
      setStatus('error');
      setMessage(micErrorMessage(null));
      return;
    }
    recorderRef.current = recorder;
    chunksRef.current = [];
    recorder.ondataavailable = e => { if (e.data && e.data.size) chunksRef.current.push(e.data); };
    recorder.onstop = () => finish(recorder.mimeType || mimeType);

    const readLevel = startLevelMeter(stream);
    startedAtRef.current = Date.now();
    setSeconds(0);
    setLevels(emptyLevels());
    tickRef.current = setInterval(() => {
      const elapsed = (Date.now() - startedAtRef.current) / 1000;
      setSeconds(elapsed);
      if (readLevel) setLevels(prev => [...prev.slice(1), readLevel()]);
      if (elapsed >= MAX_RECORD_SECONDS) stop();
    }, 120);
    recorder.start(1000); // 1초마다 조각 저장 → 중간에 멈춰도 앞부분이 남는다
    setStatus('recording');
  }

  function stop() {
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== 'inactive') recorder.stop();
  }

  function finish(mime) {
    const elapsed = (Date.now() - startedAtRef.current) / 1000;
    cleanupStream();
    recorderRef.current = null;
    const { file, error } = buildRecordingFile(chunksRef.current, mime);
    chunksRef.current = [];
    if (error) {
      setStatus('error');
      setMessage(error);
      return;
    }
    const url = URL.createObjectURL(file);
    urlRef.current = url;
    setRecording({ file, url, seconds: elapsed });
    setStatus('recorded');
    onRecorded?.(file);
  }

  function reset() {
    clearRecording();
    setStatus('idle');
    setMessage('');
    setSeconds(0);
  }

  return (
    <div className={`recorder ${status === 'recording' ? 'is-recording' : ''}`}>
      <div className="recorder-head">
        <span className="recorder-title">🎙 바로 녹음하기</span>
        <span className="recorder-badge">새 기능</span>
      </div>

      {blocker ? (
        <p className="recorder-note">{BLOCKER_MESSAGE[blocker]}</p>
      ) : status === 'recording' ? (
        <div className="recorder-row">
          <button type="button" className="rec-btn stop" onClick={stop} aria-label="녹음 정지">■</button>
          <span className="rec-time">{formatDuration(seconds)}</span>
          <div className="rec-wave" aria-hidden="true">
            {levels.map((level, i) => (
              <i key={i} style={{ height: `${Math.max(3, Math.round(level * 24))}px` }} />
            ))}
          </div>
          <span className="rec-live">녹음 중</span>
        </div>
      ) : status === 'recorded' && recording ? (
        <div className="recorder-done">
          <audio controls src={recording.url} preload="metadata" />
          <div className="recorder-row">
            <span className="rec-file">{recording.file.name} · {formatDuration(recording.seconds)}</span>
            <button type="button" className="btn small" onClick={reset} disabled={disabled}>다시 녹음</button>
          </div>
          <p className="recorder-note">[요약 및 일정 추출]을 누르면 이 녹음을 분석합니다.</p>
        </div>
      ) : (
        <div className="recorder-row">
          <button type="button" className="rec-btn" onClick={start} disabled={disabled} aria-label="녹음 시작">●</button>
          <span className="recorder-hint">버튼을 누르면 마이크로 회의를 녹음합니다.</span>
        </div>
      )}

      {message && <p className="recorder-error" role="alert">{message}</p>}
    </div>
  );
}
