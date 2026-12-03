import React, { useState, useEffect, useCallback, useRef } from 'react';
import { listProposals } from './api/client';
import PlanPage from './pages/PlanPage';
import MeetingPage from './pages/MeetingPage';
import InboxPage from './pages/InboxPage';
import DashboardPage from './pages/DashboardPage';
import CalendarPage from './pages/CalendarPage';

export default function App() {
  const [currentView, setCurrentView] = useState('planner');

  const [proposals, setProposals] = useState([]);
  const [proposalError, setProposalError] = useState('');
  const requestVersion = useRef(0);
  const refreshProposals = useCallback(async () => {
    const version = ++requestVersion.current;
    try {
      const result = await listProposals();
      if (version !== requestVersion.current) return;
      setProposals((result.proposals ?? []).filter(p => p.status === 'pending'));
      setProposalError('');
    } catch (err) {
      if (version !== requestVersion.current) return;
      setProposalError(err.message || '검토함 조회 실패');
    }
  }, []);
  useEffect(() => {
    refreshProposals();
    const timer = setInterval(refreshProposals, 5000);
    window.addEventListener('focus', refreshProposals);
    return () => { clearInterval(timer); window.removeEventListener('focus', refreshProposals); requestVersion.current++; };
  }, [refreshProposals]);

  const pendingCount = proposalError ? 0 : proposals.length;

  const navItems = [
    { key: 'dashboard', label: '대시보드', shortLabel: '대시보드', ico: '▦' },
    { key: 'calendar', label: '캘린더', shortLabel: '캘린더', ico: '▣' },
    { key: 'planner', label: 'AI 계획 세분화', shortLabel: 'AI 계획', ico: '✧', tag: 'AI' },
    { key: 'meetings', label: '회의록 분석', shortLabel: '회의록', ico: '◉', tag: 'AI' },
    { key: 'inbox', label: '채팅 일정 추출', shortLabel: '채팅 추출', ico: '▤', count: pendingCount },
  ];

  const viewNames = {
    dashboard: '대시보드',
    calendar: '캘린더',
    planner: 'AI 계획 세분화',
    meetings: '회의록 분석',
    inbox: '채팅 일정 추출'
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">✦</div>
          <div>
            <strong>flowday</strong>
            <span>TEAM WORKSPACE</span>
          </div>
        </div>

        <div className="workspace-picker">
          <div className="workspace-avatar">N</div>
          <div>
            <strong>넥스트 프로젝트</strong>
            <small>Team workspace</small>
          </div>
          <span className="chevron">⌄</span>
        </div>

        <div className="nav-heading">WORKSPACE</div>
        <nav className="nav">
          {navItems.map(item => (
            <button
              key={item.key}
              className={`nav-link ${currentView === item.key ? 'active' : ''}`}
              aria-current={currentView === item.key ? 'page' : undefined}
              onClick={() => setCurrentView(item.key)}
            >
              <span className="nav-ico">{item.ico}</span> {item.label}
              {item.tag && <span className="tag-new">{item.tag}</span>}
              {item.count > 0 && <span className="nav-count">{item.count}</span>}
            </button>
          ))}
        </nav>

        <div className="nav-heading teams-heading">MY PROJECTS</div>
        <div className="project-links">
          <button className="project-link" onClick={() => setCurrentView('planner')}>
            <span className="project-dot violet"></span> 오픈소스 SW 팀 프로젝트
          </button>
          <button className="project-link" onClick={() => setCurrentView('calendar')}>
            <span className="project-dot mint"></span> 학기 학습 계획
          </button>
        </div>

        <div className="sidebar-bottom">
          <div className="plan-card">
            <span className="sparkle">✦</span>
            <strong>흩어진 약속을 한곳에</strong>
            <p>계획, 회의, 채팅의 일정을 하나의 캘린더로.</p>
            <button onClick={() => setCurrentView('planner')}>
              AI 계획 만들기 <span>↗</span>
            </button>
          </div>
          <div className="profile">
            <div className="profile-icon">박</div>
            <div>
              <strong>박수현</strong>
              <small>프론트엔드 개발자</small>
            </div>
            <span>•••</span>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="mobile-brand">
            <div className="brand-mark small">✦</div>
            <strong>flowday</strong>
            <span className="mobile-divider">/</span>
            <span className="mobile-current">{viewNames[currentView]}</span>
          </div>
          <div className="breadcrumb">
            Workspace <span>/</span> <strong>{viewNames[currentView]}</strong>
          </div>
          <div className="top-actions">
            <span className="demo-pill">
              <span className="live-dot"></span> 인터랙티브 데모 (박수현 브랜치)
            </span>
            <div className="mini-avatar">박</div>
          </div>
        </header>

        {currentView === 'dashboard' && <DashboardPage onNavigate={setCurrentView} />}
        {currentView === 'calendar' && <CalendarPage />}
        {currentView === 'planner' && <PlanPage onNavigate={setCurrentView} />}
        {currentView === 'meetings' && <MeetingPage onNavigate={setCurrentView} />}
        {currentView === 'inbox' && <InboxPage proposals={proposals} error={proposalError} onRefresh={refreshProposals} />}
      </main>

      <nav className="mobile-bottom-nav" aria-label="모바일 하단 메뉴">
        {navItems.map(item => (
          <button
            key={item.key}
            className={`mobile-nav-item ${currentView === item.key ? 'active' : ''}`}
            aria-current={currentView === item.key ? 'page' : undefined}
            onClick={() => setCurrentView(item.key)}
          >
            <span className="mobile-nav-ico">
              {item.ico}
              {item.count > 0 && <em className="mobile-badge">{item.count}</em>}
            </span>
            <span className="mobile-nav-label">{item.shortLabel}</span>
          </button>
        ))}
      </nav>
    </div>
  );
}