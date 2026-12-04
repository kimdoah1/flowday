import React, { useState, useEffect, useCallback, useRef } from 'react';
import { listProposals, workspaceMe, createInvite, logoutWorkspace } from './api/client';
import PlanPage from './pages/PlanPage';
import MeetingPage from './pages/MeetingPage';
import InboxPage from './pages/InboxPage';
import DashboardPage from './pages/DashboardPage';
import CalendarPage from './pages/CalendarPage';

import WorkspaceGate from './components/WorkspaceGate';

export default function App() {
  return <WorkspaceGate>{(member,initialInvite)=><TeamApp key={member?.workspace_id || 'legacy'} member={member} initialInvite={initialInvite}/>}</WorkspaceGate>;
}

function TeamApp({member,initialInvite}) {
  const [members,setMembers]=useState(member?.members || []);
  const [share,setShare]=useState(initialInvite);
  const [shareError,setShareError]=useState('');
  const [shareBusy,setShareBusy]=useState(false);
  useEffect(()=>{
    if(!member)return;
    const timer=setInterval(()=>workspaceMe().then(v=>setMembers(v.members)).catch(()=>{}),10000);
    return()=>clearInterval(timer);
  },[member?.workspace_id]);
  async function inviteTeam(){
    setShareBusy(true);setShareError('');
    try{setShare(await createInvite());}catch(e){setShareError(e.message);}finally{setShareBusy(false);}
  }
  async function leave(){
    try {await logoutWorkspace();window.location.reload();}catch(e){setShareError(e.message);}
  }
  const inviteUrl=share ? `${window.location.origin}/?invite=${share.invite_token}` : '';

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
            <strong>{member?.workspace_name || 'Flowday'}</strong>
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

        {member&&<div className="team-invite"><button className="btn" onClick={inviteTeam} disabled={shareBusy}>＋ 팀원 초대 · 7일 링크</button></div>}

        <div className="sidebar-bottom">
          <div className="plan-card">
            <span className="sparkle">✦</span>
            <strong>흩어진 약속을 한곳에</strong>
            <p>계획, 회의, 채팅의 일정을 하나의 캘린더로.</p>
            <button onClick={() => setCurrentView('planner')}>
              AI 계획 만들기 <span>↗</span>
            </button>
          </div>
          {member ? <>
            <div className="team-members"><strong>함께하는 팀원 · {members.length}</strong>{members.map(person=><div key={person.id}><span className="member-dot" style={{background:person.color}}/>{person.name}{person.id===member.member_id?' (나)':''}</div>)}</div>
            <div className="profile"><div className="profile-icon" style={{background:member.color,color:'#fff'}}>{member.name.slice(0,1)}</div><div><strong>{member.name}</strong><small>팀 캘린더 참여 중</small></div><button className="logout-button" onClick={leave}>로그아웃</button></div>
          </> : <div className="profile"><strong>공유 캘린더</strong></div>}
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
              <span className="live-dot"></span> {member?.workspace_name || '팀 캘린더'}
            </span>
            {member&&<><button className="btn mobile-share-button" onClick={inviteTeam} disabled={shareBusy}>초대</button><button className="mini-avatar" style={{background:member.color,color:'#fff',border:0}} title={`${member.name} · 로그아웃`} aria-label={`${member.name} 로그아웃`} onClick={leave}>{member.name.slice(0,1)}</button></>}
          </div>
        </header>

        {shareError&&<p role="alert" className="event-error">{shareError}</p>}
        {member&&<div className="mobile-team-members">{members.map(person=><span key={person.id}><i className="member-dot" style={{background:person.color}}/>{person.name}</span>)}</div>}
        {currentView === 'dashboard'  && <DashboardPage onNavigate={setCurrentView} />}
        {currentView === 'calendar' && <CalendarPage />}
        {currentView === 'planner' && <PlanPage onNavigate={setCurrentView} />}
        {currentView === 'meetings' && <MeetingPage onNavigate={setCurrentView} />}
        {currentView === 'inbox' && <InboxPage proposals={proposals} error={proposalError} onRefresh={refreshProposals} teamMode={!!member} />}
      </main>

      {share&&<div className="share-backdrop"><section className="share-dialog" role="dialog" aria-modal="true" aria-label="팀원 초대">
        <h2>함께 쓸 팀원을 초대하세요</h2><p>이 링크로 이름과 비밀번호를 정해 참여할 수 있어요.</p>
        <label className="field">초대 링크<input readOnly value={inviteUrl} onFocus={e=>e.target.select()}/></label>
        <p>만료: {new Date(share.expires_at).toLocaleString('ko-KR')}<br/>기존 팀원의 로그인과 저장된 일정은 유지됩니다.</p>
        <div className="share-actions"><button className="btn primary" onClick={async()=>{try{await navigator.clipboard.writeText(inviteUrl);setShare({...share,copied:true});}catch{setShareError('링크를 선택해 직접 복사해 주세요.');}}}>{share.copied?'복사했어요':'링크 복사'}</button><button className="btn" onClick={()=>setShare(null)}>닫기</button></div>
      </section></div>}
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
