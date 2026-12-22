import { create } from 'zustand';
import type { UserProfile, UserRole } from '@/types/domain';

interface AuthState {
  token: string | null;
  refreshToken: string | null;
  user: UserProfile | null;
  setSession: (token: string, user: UserProfile, refreshToken?: string | null) => void;
  clearSession: () => void;
  homePathForRole: (role?: UserRole) => string;
}

const STORAGE_TOKEN_KEY = 'bloodbridge_token';
const STORAGE_REFRESH_KEY = 'bloodbridge_refresh_token';
const STORAGE_USER_KEY = 'bloodbridge_user';

function loadSaved(): { token: string | null; refreshToken: string | null; user: UserProfile | null } {
  try {
    const token = localStorage.getItem(STORAGE_TOKEN_KEY);
    const refreshToken = localStorage.getItem(STORAGE_REFRESH_KEY);
    const rawUser = localStorage.getItem(STORAGE_USER_KEY);
    const user = rawUser ? (JSON.parse(rawUser) as UserProfile) : null;
    return { token, refreshToken, user };
  } catch {
    return { token: null, refreshToken: null, user: null };
  }
}

const initial = loadSaved();

export const useAuthStore = create<AuthState>((set) => ({
  token: initial.token,
  refreshToken: initial.refreshToken,
  user: initial.user,
  setSession: (token, user, refreshToken = null) => {
    localStorage.setItem(STORAGE_TOKEN_KEY, token);
    localStorage.setItem(STORAGE_USER_KEY, JSON.stringify(user));
    if (refreshToken) {
      localStorage.setItem(STORAGE_REFRESH_KEY, refreshToken);
    } else if (refreshToken === null) {
      localStorage.removeItem(STORAGE_REFRESH_KEY);
    }
    set({ token, user, refreshToken });
  },
  clearSession: () => {
    localStorage.removeItem(STORAGE_TOKEN_KEY);
    localStorage.removeItem(STORAGE_REFRESH_KEY);
    localStorage.removeItem(STORAGE_USER_KEY);
    set({ token: null, refreshToken: null, user: null });
  },
  homePathForRole: (role) => {
    switch (role) {
      case 'donor':
        return '/dashboard/donor';
      case 'institution':
        return '/dashboard/institution';
      case 'verifier':
        return '/dashboard/verifier';
      case 'admin':
        return '/dashboard/admin';
      default:
        return '/dashboard/requester';
    }
  },
}));
