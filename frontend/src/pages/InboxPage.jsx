import React, { useEffect, useState } from 'react';
import { approveProposal, rejectProposal, workspaceMe, connectDiscord } from '../api/client';

export default function InboxPage({ proposals = [], error = '', onRefresh = async () => {}, teamMode = false }) {
  const [connection,setConnection]=useState(null);
  const [connectionError,setConnectionError]=useState('');
  const [showConnect,setShowConnect]=useState(false);
  const [code,setCode]=useState('');
  const [confirmed,setConfirmed]=useState(false);
  const [busy,setBusy]=useState(false);
  useEffect(()=>{
    if(!teamMode)return;
    let active=true;
    const refresh=()=>workspaceMe().then(v=>{if(active)setConnection(v);}).catch(e=>{if(active){setConnection(null);setConnectionError(e.message);}});
    refresh();const timer=setInterval(refresh,5000);
    return()=>{active=false;clearInterval(timer);};
  },[teamMode]);
  async function handleConnect(e){
    e.preventDefault();setBusy(true);setConnectionError('');
    try{
      await connectDiscord({pairing_code:code,confirm_transfer:confirmed});
      setCode('');setShowConnect(false);setConfirmed(false);
      setConnection(await workspaceMe());await onRefresh();
    }catch(e){setConnectionError(e.message);}finally{setBusy(false);}
  }
  const handleApprove = async (id) => {
    try {
      await approveProposal(id);
      alert('일정이 승인되어 캘린더에 추가되었습니다.');
      await onRefresh();
    } catch (err) {
      alert('승인 처리 실패');
    }
  };

  const handleReject = async (id) => {
    try {
      await rejectProposal(id);
      alert('후보 일정을 거절(삭제)했습니다.');
      await onRefresh();
    } catch (err) {
      alert('거절 처리 실패');
    }
  };

  return (
    <div className="content">
      <div className="page-heading">
        <div>
          <p className="eyebrow">SMART CHAT CAPTURE</p>
          <h1>▤ 채팅 일정 추출 (검토함)</h1>
          <p className="subtitle">대화 속 날짜와 약속을 발견하고, 승인한 일정만 캘린더에 반영합니다.</p>
        </div>
      </div>

      {teamMode && <div className="panel discord-connect-panel">
        <div className="panel-head">
          <h3 className="panel-title">Discord 연동</h3>
          {!connection?.discord_connected && <button className="btn primary" disabled={!connection?.discord_connect_available || busy} onClick={()=>setShowConnect(true)}>Discord 연동하기</button>}
        </div>
        <p role="status">{connection?.discord_connected ? '● 연결됨 · 지정 채널의 새 일정 후보가 이 캘린더로 들어옵니다.' : connection ? '○ 이 캘린더에는 Discord가 연결되지 않았습니다.' : '연결 상태를 확인하고 있습니다.'}</p>
        <p className="subtitle">서버에 설정된 시연용 봇을 연결합니다. 과거 메시지와 다른 캘린더의 일정은 가져오지 않습니다.</p>
        {connection && !connection.discord_connect_available && !connection.discord_connected && <p>운영자가 시연용 봇과 연결 코드를 설정해야 합니다.</p>}
        {showConnect && <form onSubmit={handleConnect} className="discord-connect-form">
          <label className="field">연결 코드<input type="password" autoComplete="off" value={code} onChange={e=>setCode(e.target.value)} required maxLength={128} placeholder="시연용 연결 코드" /></label>
          <label className="discord-transfer-confirm"><input type="checkbox" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)} required /> 다른 캘린더에 연결돼 있다면 이 캘린더로 연결을 이동합니다. 기존 일정은 그대로 유지됩니다.</label>
          <div className="share-actions"><button className="btn primary" disabled={busy || !confirmed}>{busy?'연결 중…':'이 캘린더에 연결'}</button><button type="button" className="btn" disabled={busy} onClick={()=>{setShowConnect(false);setCode('');setConfirmed(false);}}>취소</button></div>
        </form>}
        {connectionError && <p className="event-error" role="alert">{connectionError}</p>}
      </div>}

      <div className="panel">
        <div className="panel-head">
          <h3 className="panel-title">일정 후보 검토 ({proposals.length}개 대기 중)</h3>
          <button className="btn small" onClick={onRefresh}>새로고침</button>
        </div>
        {error && <p className="event-error" role="alert">{error}</p>}
        {proposals.length === 0 ? (
          <div className="empty-note">{error ? '서버 연결을 확인한 뒤 다시 시도해 주세요.' : '검토할 대기 중인 일정이 없습니다.'}</div>
        ) : (
          proposals.map((p) => (
            <div key={p.proposal_id} className="proposal">
              <div className="proposal-body">
                <strong>{p.title}</strong>
                <p>"{p.original_text}"</p>
                <span className="proposal-source">{p.start_at} · 출처: {p.source}</span>
              </div>
              <div className="proposal-actions">
                <button className="btn small primary" onClick={() => handleApprove(p.proposal_id)}>승인</button>
                <button className="btn small" onClick={() => handleReject(p.proposal_id)}>거절</button>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
