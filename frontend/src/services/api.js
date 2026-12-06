const API_BASE = import.meta.env.VITE_API_BASE_URL || '';

function getToken() {
  return localStorage.getItem('avlgi_token') || '';
}

async function request(path, options = {}) {
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {}),
  };
  const token = getToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  const text = await res.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { error: text || 'Invalid server response' };
  }

  if (!res.ok) {
    const err = new Error(data.error || `Request failed (${res.status})`);
    err.status = res.status;
    err.code = data.code;
    err.data = data;
    throw err;
  }
  return data;
}

export const api = {
  // Auth
  login: (payload) => request('/api/auth/login', { method: 'POST', body: JSON.stringify(payload) }),
  register: (payload) => request('/api/auth/register', { method: 'POST', body: JSON.stringify(payload) }),
  verifyEmail: (payload) => request('/api/auth/verify-email', { method: 'POST', body: JSON.stringify(payload) }),
  resendVerification: (email) =>
    request('/api/auth/resend-verification', { method: 'POST', body: JSON.stringify({ email }) }),
  forgotPassword: (email) =>
    request('/api/auth/forgot-password', { method: 'POST', body: JSON.stringify({ email }) }),
  resetPassword: (payload) =>
    request('/api/auth/reset-password', { method: 'POST', body: JSON.stringify(payload) }),
  changePassword: (payload) =>
    request('/api/auth/change-password', { method: 'POST', body: JSON.stringify(payload) }),
  me: () => request('/api/auth/me'),

  // Wings & Dashboard
  getWings: () => request('/api/wings'),
  getDashboard: () => request('/api/wings/dashboard'),
  updateWing: (wingId, payload) =>
    request(`/api/wings/${wingId}`, { method: 'PUT', body: JSON.stringify(payload) }),

  // Members
  getMembers: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, String(v));
    });
    return request(`/api/members?${qs.toString()}`);
  },
  getPendingMembers: () => request('/api/members/pending'),
  getMember: (userId) => request(`/api/members/${userId}`),
  updateMember: (userId, payload) =>
    request(`/api/members/${userId}`, { method: 'PUT', body: JSON.stringify(payload) }),
  approveMember: (userId) => request(`/api/members/${userId}/approve`, { method: 'POST' }),
  rejectMember: (userId) => request(`/api/members/${userId}/reject`, { method: 'POST' }),
  updateMemberStatus: (userId, status) =>
    request(`/api/members/${userId}/status`, { method: 'PATCH', body: JSON.stringify({ status }) }),
  createWingAdmin: (payload) =>
    request('/api/members/wing-admin', { method: 'POST', body: JSON.stringify(payload) }),

  // Events
  getEvents: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') qs.set(k, String(v));
    });
    return request(`/api/events?${qs.toString()}`);
  },
  createEvent: (payload) =>
    request('/api/events', { method: 'POST', body: JSON.stringify(payload) }),
  updateEvent: (eventId, payload) =>
    request(`/api/events/${eventId}`, { method: 'PUT', body: JSON.stringify(payload) }),
  cancelEvent: (eventId) => request(`/api/events/${eventId}/cancel`, { method: 'POST' }),
  deleteEvent: (eventId) => request(`/api/events/${eventId}`, { method: 'DELETE' }),
  uploadPosterBase64: (filename, data) =>
    request('/api/events/poster/upload', {
      method: 'POST',
      body: JSON.stringify({ filename, data }),
    }),

  // Notifications & Announcements
  getNotifications: () => request('/api/notifications'),
  markNotificationRead: (id) => request(`/api/notifications/${id}/read`, { method: 'POST' }),
  markAllNotificationsRead: () => request('/api/notifications/read-all', { method: 'POST' }),
  getAnnouncements: () => request('/api/announcements'),
  createAnnouncement: (payload) =>
    request('/api/announcements', { method: 'POST', body: JSON.stringify(payload) }),
  deleteAnnouncement: (id) => request(`/api/announcements/${id}`, { method: 'DELETE' }),
};
