import * as mock from './mock';

export const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true';
const BASE_URL = '/api';
const workspaceHeader = () => typeof window === 'undefined' ? '' : new URLSearchParams(window.location.search).get('calendar') || '';

const request = async (url, options = {}) => {
  const res = await fetch(`${BASE_URL}${url}`, {
    headers: { 'Content-Type': 'application/json', 'X-Flowday-Request': '1', 'X-Workspace-ID': workspaceHeader(), ...options.headers },
    ...options,
  });
  if (!res.ok) {
    const errorData = await res.json().catch(() => ({ detail: '요청 처리 실패' }));
    throw new Error(typeof errorData.detail === 'string' ? errorData.detail : JSON.stringify(errorData.detail || '서버 오류'));
  }
  return res.status === 204 ? null : res.json();
};

export const listEvents = async (start, end) => {
  if (USE_MOCK) return mock.mockListEvents();
  const query = start && end ? `?start=${start}&end=${end}` : '';
  return request(`/events${query}`);
};

export const createEvent = async (payload) => {
  if (USE_MOCK) return mock.mockCreateEvent(payload);
  return request('/events', { method: 'POST', body: JSON.stringify(payload) });
};

export const updateEvent = async (eventId, payload) => {
  if (USE_MOCK) return mock.mockUpdateEvent(eventId, payload);
  return request(`/events/${eventId}`, { method: 'PATCH', body: JSON.stringify(payload) });
};

export const deleteEvent = async (eventId) => {
  if (USE_MOCK) return mock.mockDeleteEvent(eventId);
  return request(`/events/${eventId}`, { method: 'DELETE' });
};

export const getGoogleAuthStatus = async () => {
  if (USE_MOCK) return { configured: false, connected: false, email: '' };
  return request('/auth/google/status');
};

export const syncGoogleCalendar = async () => {
  if (USE_MOCK) return { status: 'ok', pushed: 0 };
  return request('/auth/google/sync', { method: 'POST' });
};

export const disconnectGoogleCalendar = async () => {
  if (USE_MOCK) return { connected: false };
  return request('/auth/google/disconnect', { method: 'POST' });
};

export const aiPlan = async (payload) => {
  if (USE_MOCK) return mock.mockAiPlan(payload);
  return request('/ai/plan', { method: 'POST', body: JSON.stringify(payload) });
};

export const extractSchedule = async (payload) => {
  if (USE_MOCK) return mock.mockExtractSchedule(payload);
  return request('/ai/extract', { method: 'POST', body: JSON.stringify(payload) });
};

export const uploadMeeting = async (file, name) => {
  if (USE_MOCK) return mock.mockUploadMeeting();
  const formData = new FormData();
  if (file) formData.append('file', file);
  if (name) formData.append('name', name);
  const res = await fetch(`${BASE_URL}/meetings`, { method: 'POST', headers: { 'X-Flowday-Request': '1', 'X-Workspace-ID': workspaceHeader() }, body: formData });
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    throw new Error(typeof error.detail === 'string' ? error.detail : '회의 업로드 실패');
  }
  return res.json();
};

export const getMeeting = async (meetingId) => {
  if (USE_MOCK) return mock.mockGetMeeting(meetingId);
  return request(`/meetings/${meetingId}`);
};

export const listProposals = async () => {
  if (USE_MOCK) return mock.mockListProposals();
  return request('/proposals');
};

export const createProposal = async (payload) => {
  if (USE_MOCK) return mock.mockCreateProposal(payload);
  return request('/proposals', { method: 'POST', body: JSON.stringify(payload) });
};

export const approveProposal = async (id) => {
  if (USE_MOCK) return mock.mockApproveProposal(id);
  return request(`/proposals/${id}/approve`, { method: 'POST' });
};

export const rejectProposal = async (id) => {
  if (USE_MOCK) return mock.mockRejectProposal(id);
  return request(`/proposals/${id}/reject`, { method: 'POST' });
};
export const workspaceMode = () => request('/workspaces/mode');
export const workspaceMe = () => request('/workspaces/me');
export const connectDiscord = payload => request('/workspaces/discord/connect', {method:'POST',body:JSON.stringify(payload)});
export const createWorkspace = payload => request('/workspaces', {method:'POST', body:JSON.stringify(payload)});
export const inviteInfo = token => request(`/workspaces/invites/${encodeURIComponent(token)}`);
export const joinWorkspace = (token,payload) => request(`/workspaces/invites/${encodeURIComponent(token)}/join`, {method:'POST',body:JSON.stringify(payload)});
export const loginWorkspace = (id,payload) => request(`/workspaces/${encodeURIComponent(id)}/login`, {method:'POST',body:JSON.stringify(payload)});
export const createInvite = () => request('/workspaces/invite', {method:'POST'});
export const logoutWorkspace = () => request('/workspaces/logout', {method:'POST'});
