import axios from 'axios';
import { useAuthStore } from '@/store/authStore';
import { cognitoRefreshSession, isCognitoEnabled } from '@/services/cognito';
import type {
  AnalyticsPayload,
  AuditEvent,
  AuthResponse,
  BloodGroup,
  BloodRequest,
  ComponentType,
  ConsentItem,
  DonorNotification,
  DonorProfile,
  GeoOverview,
  Institution,
  InventoryItem,
  RequestMatchesPayload,
  RequestUrgency,
  UserProfile,
  UserRole,
} from '@/types/domain';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 15000,
});

api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().token;
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (resp) => resp,
  async (error) => {
    const originalConfig = error?.config as (typeof error.config & { _retried?: boolean }) | undefined;
    const state = useAuthStore.getState();

    // Auto-refresh expired Cognito ID token once before logging user out
    if (
      error?.response?.status === 401 &&
      isCognitoEnabled() &&
      state.refreshToken &&
      originalConfig &&
      !originalConfig._retried
    ) {
      originalConfig._retried = true;
      try {
        const refreshed = await cognitoRefreshSession(state.refreshToken);
        state.setSession(refreshed.idToken, refreshed.user, state.refreshToken);
        originalConfig.headers.Authorization = `Bearer ${refreshed.idToken}`;
        return api.request(originalConfig);
      } catch {
        state.clearSession();
      }
    }

    const apiMessage = error?.response?.data?.error?.message;
    if (apiMessage) {
      error.message = apiMessage;
    }
    if (error?.response?.status === 401 && useAuthStore.getState().token) {
      useAuthStore.getState().clearSession();
    }
    return Promise.reject(error);
  }
);

export const authApi = {
  login: async (email: string, password: string) =>
    (await api.post<AuthResponse>('/v1/auth/login', { email, password })).data,
  register: async (payload: {
    email: string;
    password: string;
    fullName: string;
    role: UserRole;
    city?: string;
    district?: string;
  }) => (await api.post<AuthResponse>('/v1/auth/register', payload)).data,
  demoAccounts: async () =>
    (
      await api.get<{
        note: string;
        password: string;
        accounts: Array<{ role: UserRole; email: string; label: string }>;
      }>('/v1/auth/demo-accounts')
    ).data,
};

export const userApi = {
  syncProfile: async (payload?: { city?: string; district?: string }) =>
    (await api.post<UserProfile>('/v1/users/sync', payload || {})).data,
  consents: async () => (await api.get<ConsentItem[]>('/v1/users/me/consents')).data,
  updateConsent: async (purpose: ConsentItem['purpose'], granted: boolean) =>
    (await api.patch<ConsentItem>('/v1/users/me/consents', { purpose, granted })).data,
  requestDeactivation: async () =>
    (await api.post<{ message: string }>('/v1/users/me/deactivation-request')).data,
};

export const donorApi = {
  profile: async () => (await api.get<DonorProfile>('/v1/donors/profile')).data,
  upsertProfile: async (payload: {
    bloodGroup: BloodGroup;
    city: string;
    district: string;
    lat: number;
    lon: number;
    notificationRadiusKm: number;
    availability: boolean;
  }) => (await api.post<DonorProfile>('/v1/donors/profile', payload)).data,
  setAvailability: async (availability: boolean) =>
    (await api.patch<DonorProfile>('/v1/donors/availability', { availability })).data,
  updatePreferences: async (payload: { notificationRadiusKm?: number; preferredChannels?: string[] }) =>
    (await api.patch<DonorProfile>('/v1/donors/preferences', payload)).data,
  notifications: async () => (await api.get<DonorNotification[]>('/v1/donors/notifications')).data,
  respond: async (payload: { requestId: string; notificationId: string; decision: 'accept' | 'decline'; note?: string }) =>
    (await api.post('/v1/donors/responses', payload)).data,
  history: async () => (await api.get<DonorNotification[]>('/v1/donors/history')).data,
};

export const requestsApi = {
  list: async (status?: string) =>
    (await api.get<BloodRequest[]>('/v1/requests', { params: status ? { status } : undefined })).data,
  get: async (id: string) => (await api.get<BloodRequest>(`/v1/requests/${id}`)).data,
  create: async (payload: {
    institutionId: string;
    bloodGroup: BloodGroup;
    component: ComponentType;
    quantityUnits: number;
    urgency: RequestUrgency;
    clinicalNotes: string;
    searchRadiusKm: number;
  }) =>
    (
      await api.post<BloodRequest>('/v1/requests', payload, {
        headers: { 'Idempotency-Key': `ui_${crypto.randomUUID()}` },
      })
    ).data,
  cancel: async (id: string) => (await api.post<BloodRequest>(`/v1/requests/${id}/cancel`)).data,
  verify: async (
    id: string,
    payload: {
      action: 'start_review' | 'approve' | 'reject' | 'mark_coordination' | 'fulfill' | 'partially_fulfill';
      note?: string;
    }
  ) => (await api.post<BloodRequest>(`/v1/requests/${id}/verify`, payload)).data,
  matches: async (id: string) => (await api.get<RequestMatchesPayload>(`/v1/requests/${id}/matches`)).data,
  runMatching: async (id: string, radiusKm?: number) =>
    (await api.post(`/v1/matching/${id}/run`, { radiusKm })).data,
  expandMatching: async (id: string, addRadiusKm = 10) =>
    (await api.post(`/v1/matching/${id}/expand`, { addRadiusKm })).data,
};

export const institutionsApi = {
  nearby: async (params?: { lat?: number; lon?: number; radiusKm?: number }) =>
    (await api.get<Institution[]>('/v1/institutions/nearby', { params })).data,
  get: async (id: string) => (await api.get<Institution>(`/v1/institutions/${id}`)).data,
  upsertInventory: async (payload: {
    institutionId?: string;
    bloodGroup: BloodGroup;
    component: ComponentType;
    availableUnits: number;
  }) => (await api.post<InventoryItem>('/v1/institutions/inventory', payload)).data,
  respondToRequest: async (requestId: string, payload: { availableUnits: number; canFulfill: boolean; note: string }) =>
    (await api.post(`/v1/institutions/requests/${requestId}/respond`, payload)).data,
};

export const geoApi = {
  overview: async (params?: { lat?: number; lon?: number; radiusKm?: number; bloodGroup?: string }) =>
    (await api.get<GeoOverview>('/v1/geospatial/overview', { params })).data,
};

export const adminApi = {
  analytics: async () => (await api.get<AnalyticsPayload>('/v1/admin/analytics')).data,
  institutions: async () => (await api.get<Institution[]>('/v1/admin/institutions')).data,
  approveInstitution: async (id: string, note = '') =>
    (await api.post<Institution>(`/v1/admin/institutions/${id}/approve`, { note })).data,
  suspendInstitution: async (id: string, note = '') =>
    (await api.post<Institution>(`/v1/admin/institutions/${id}/suspend`, { note })).data,
  flaggedRequests: async () => (await api.get<BloodRequest[]>('/v1/admin/requests/flagged')).data,
  auditEvents: async (limit = 40) => (await api.get<AuditEvent[]>('/v1/admin/audit-events', { params: { limit } })).data,
  eventLog: async () =>
    (
      await api.get<{
        events: Array<{ eventId: string; detailType: string; publishedAt: string; detail: Record<string, unknown> }>;
        queuedJobsCount: number;
        sentEmailsCount: number;
      }>('/v1/notifications/event-log')
    ).data,
};
