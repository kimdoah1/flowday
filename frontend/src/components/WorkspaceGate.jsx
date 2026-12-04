import React, {useEffect, useState} from 'react';
import {workspaceMode,workspaceMe,createWorkspace,inviteInfo,joinWorkspace,loginWorkspace} from '../api/client';

export default function WorkspaceGate({children}) {
  const params=new URLSearchParams(window.location.search);
  const invite=params.get('invite');
  const calendar=params.get('calendar') || localStorage.getItem('flowday_calendar') || '';
  const [state,setState]=useState({loading:true});
  const [tab,setTab]=useState(invite?'join':calendar?'login':'create');
  const [name,setName]=useState(localStorage.getItem('flowday_name')||'');
  const [password,setPassword]=useState('');
  const [calendarName,setCalendarName]=useState('');
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  useEffect(()=>{
    let live=true;
    (async()=>{
      try {
        const mode=await workspaceMode();
        if(!mode.enabled){if(live)setState({legacy:true});return;}
        if(invite){const info=await inviteInfo(invite);if(live)setState({invite:info});return;}
        try {const me=await workspaceMe();if(live)setState(calendar && me.workspace_id!==calendar?{}:{me});}
        catch {if(live)setState({});}
      } catch(e){if(live){setState({invalid:!!invite});setError(e.message);}}
    })();
    return()=>{live=false;};
  },[]);
  async function submit(e){
    e.preventDefault();setBusy(true);setError('');
    try {
      const payload={name,password};
      let result;
      if(tab==='create') result=await createWorkspace({...payload,calendar_name:calendarName});
      else if(tab==='join') result=await joinWorkspace(invite,payload);
      else result=await loginWorkspace(calendar,payload);
      localStorage.setItem('flowday_calendar',result.workspace_id);
      localStorage.setItem('flowday_name',result.name);
      const url=new URL(window.location.href);url.search='';url.searchParams.set('calendar',result.workspace_id);
      window.history.replaceState({},'',url);
      setPassword('');setState({me:await workspaceMe(),initialInvite:result.invite_token?result:null});
    }catch(e){setError(e.message);}finally{setBusy(false);}
  }
  if(state.loading)return <div className="workspace-loading">Flowday를 여는 중…</div>;
  if(state.legacy)return children(null,null);
  if(state.me)return children(state.me,state.initialInvite);
  return <main className="welcome-shell">
    <section className="welcome-story"><div className="welcome-logo">✦ flowday</div><p className="eyebrow">OUR DAYS, TOGETHER</p>
      <h1>흩어진 계획을<br/>우리의 캘린더로.</h1><p>AI가 나눈 계획, 회의에서 정한 할 일,<br/>채팅 속 약속을 팀과 함께 관리하세요.</p>
      <div className="welcome-points"><span>✧ AI 계획</span><span>◉ 회의 녹음</span><span>▤ 채팅 일정</span></div>
      <small>초대 링크는 7일간 유효합니다.<br/>이미 참여한 팀원은 이름과 비밀번호로 다시 들어올 수 있어요.</small>
    </section>
    <section className="welcome-card">
      {invite?<><p className="eyebrow">YOU'RE INVITED</p><h2>{state.invite?.name || '캘린더 초대'}</h2><p>처음이면 새 이름과 비밀번호를 정하세요.<br/>다시 참여할 때는 기존 이름과 비밀번호를 입력하세요.</p></>:
      <><div className="welcome-tabs"><button className={tab==='create'?'active':''} onClick={()=>{setTab('create');setError('');}}>캘린더 만들기</button><button className={tab==='login'?'active':''} onClick={()=>{setTab('login');setError('');}}>다시 들어가기</button></div>
      <h2>{tab==='create'?'팀의 첫 일정을 시작하세요':'다시 만나서 반가워요'}</h2><p>팀원 모두 같은 권한으로 일정을 관리합니다.</p></>}
      {error&&<p className="event-error" role="alert">{error}</p>}
      {!state.invalid && <form onSubmit={submit}>
        {tab==='create'&&<label className="field">캘린더 이름<input required maxLength={80} value={calendarName} onChange={e=>setCalendarName(e.target.value)} placeholder="예: 오픈소스 SW 팀 프로젝트"/></label>}
        {tab==='login'&&!calendar?<p>이 기기에 저장된 캘린더가 없어요. 팀원에게 초대 링크 또는 캘린더 주소를 받아 접속해 주세요.</p>:<>
          <label className="field">내 이름<input required maxLength={40} autoComplete="username" value={name} onChange={e=>setName(e.target.value)} placeholder="팀원들에게 보일 이름"/></label>
          <label className="field">비밀번호<input type="password" required minLength={8} maxLength={128} autoComplete={tab==='create'?'new-password':'current-password'} value={password} onChange={e=>setPassword(e.target.value)} placeholder="8자 이상, 기억할 수 있는 비밀번호"/></label>
          <button className="btn primary welcome-submit" disabled={busy}>{busy?'잠시만 기다려 주세요…':tab==='create'?'캘린더 만들기':tab==='join'?'캘린더 참여하기':'로그인'}</button>
          <small>같은 캘린더 안에서는 이름이 중복될 수 없어요.<br/>현재는 비밀번호 찾기를 지원하지 않습니다.</small>
        </>}
      </form>}
      {state.invalid&&<a href="/">처음 화면으로 돌아가기</a>}
    </section>
  </main>;
}
