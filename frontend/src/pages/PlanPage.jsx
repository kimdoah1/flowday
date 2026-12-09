import React, { useState } from 'react';
import { aiPlan, createEvent } from '../api/client';

function formatEndTime(minutes) {
  const safeMinutes = Math.max(15, Math.min(Number(minutes) || 60, 14 * 60));
  const totalMinutes = 9 * 60 + safeMinutes;
  const hour = String(Math.floor(totalMinutes / 60)).padStart(2, '0');
  const minute = String(totalMinutes % 60).padStart(2, '0');
  return `${hour}:${minute}:00+09:00`;
}

export default function PlanPage({ onNavigate }) {
  const [message, setMessage] = useState('');
  const [clarification, setClarification] = useState('');
  const [planInfo, setPlanInfo] = useState(null);
  const [tasks, setTasks] = useState([]);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(false);

  const handleGenerate = async (e) => {
    e.preventDefault();
    const trimmed = message.trim();
    if (trimmed.length < 5) {
      alert('목표를 5글자 이상 입력해 주세요.');
      return;
    }

    setLoading(true);
    setClarification('');
    try {
      const res = await aiPlan({ message: trimmed });

      if (res.status === 'needs_clarification') {
        setClarification(res.message || '목표를 달성할 기한을 함께 입력해 주세요.');
        setPlanInfo(null);
        setTasks([]);
        return;
      }

      setPlanInfo({
        goal: res.goal || trimmed,
        startDate: res.start_date,
        deadline: res.deadline,
        assumptions: res.assumptions || [],
      });
      setTasks((res.tasks || []).map((t) => ({ ...t, selected: true, saved: false })));
    } catch (err) {
      alert(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleSaveToCalendar = async () => {
    if (!tasks.length || saving) return;
    setSaving(true);
    const goalLabel = planInfo?.goal || message.trim();
    try {
      for (const t of tasks.filter((task) => task.selected && !task.saved)) {
        const memoLines = [`목표: ${goalLabel}`];
        if (t.description) memoLines.push(t.description);

        await createEvent({
          title: t.title,
          start_at: `${t.date}T09:00:00+09:00`,
          end_at: `${t.date}T${formatEndTime(t.estimated_minutes)}`,
          source: 'ai_plan',
          memo: memoLines.join('\n'),
          done: false,
        });
        t.saved = true;
        setTasks((current) =>
          current.map((item) => (item === t ? { ...item, saved: true } : item))
        );
      }
      alert('선택한 일정이 캘린더에 저장되었습니다.');
      if (onNavigate) onNavigate('calendar');
    } catch (err) {
      alert('일정 저장 중 오류가 발생했습니다. 이미 저장한 항목은 재시도에서 제외됩니다.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="content">
      <div className="page-heading">
        <div>
          <p className="eyebrow">SMART PROJECT PLANNER</p>
          <h1>✦ AI 계획 세분화</h1>
          <p className="subtitle">
            원하는 목표와 조건을 자유롭게 입력하면 AI가 일정을 분석해 실행 계획을 제안합니다.
          </p>
        </div>
      </div>

      <div className="two-column">
        <section className="panel">
          <div className="panel-head">
            <h3 className="panel-title">새로운 목표 설정</h3>
          </div>
          <form onSubmit={handleGenerate}>
            <div className="field">
              <label htmlFor="goal-message">원하는 목표를 자유롭게 얘기해 볼까요?</label>
              <textarea
                id="goal-message"
                rows={5}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="12월 말까지 5km 완주하고 싶어요. 매일 30분씩 뛸 수 있어요."
                required
              />
            </div>

            {clarification && (
              <p role="status" style={{ marginBottom: '12px', color: '#b45309', fontSize: '12px' }}>
                {clarification}
              </p>
            )}

            <button
              className="btn primary"
              type="submit"
              style={{ width: '100%' }}
              disabled={loading}
            >
              {loading ? 'AI 계획 생성 중...' : '✦ 단계별 계획 생성하기'}
            </button>
          </form>
        </section>

        <section className="panel">
          <div className="panel-head">
            <h3 className="panel-title">생성된 실행 계획</h3>
          </div>

          {planInfo && (
            <div style={{ marginBottom: '14px', fontSize: '12px', color: '#475569' }}>
              <div>
                <strong>{planInfo.goal}</strong> ({planInfo.startDate} ~ {planInfo.deadline})
              </div>
              {planInfo.assumptions.map((item, i) => (
                <div key={i} style={{ marginTop: '4px', fontSize: '11px' }}>
                  • {item}
                </div>
              ))}
            </div>
          )}

          {tasks.length === 0 ? (
            <div className="result-empty">
              <div className="empty-icon">✧</div>
              <strong>새 계획을 만들어 보세요</strong>
            </div>
          ) : (
            <div>
              {tasks.map((task, idx) => (
                <label key={idx} className="step-row">
                  <input
                    type="checkbox"
                    aria-label={`${task.title} 선택`}
                    checked={task.selected}
                    disabled={task.saved}
                    onChange={(e) =>
                      setTasks((current) =>
                        current.map((t, i) =>
                          i === idx ? { ...t, selected: e.target.checked } : t
                        )
                      )
                    }
                  />
                  <div className="step-number">{idx + 1}</div>
                  <div className="step-body">
                    <strong>{task.title}</strong>
                    <small>
                      {task.date} 예정
                      {task.estimated_minutes ? ` · ${task.estimated_minutes}분` : ''}
                      {task.saved ? ' · 저장됨' : ''}
                    </small>
                    {task.description && (
                      <div style={{ fontSize: '11px', color: '#64748b', marginTop: '3px' }}>
                        {task.description}
                      </div>
                    )}
                  </div>
                </label>
              ))}
              <div className="result-action">
                <button
                  className="btn primary"
                  disabled={saving || !tasks.some((t) => t.selected && !t.saved)}
                  onClick={handleSaveToCalendar}
                >
                  ▣ 선택 일정 캘린더 등록
                </button>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}