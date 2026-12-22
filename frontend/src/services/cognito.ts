/**
 * Lightweight zero-dependency AWS Cognito User Pools client.
 * Calls the public Cognito IDP JSON API directly using fetch (no Vite Buffer/global polyfills).
 *
 * Activated when VITE_AUTH_MODE=cognito and VITE_COGNITO_USER_POOL_ID / VITE_COGNITO_CLIENT_ID are set.
 */
import type { UserProfile, UserRole } from '@/types/domain';

export const AUTH_MODE = (import.meta.env.VITE_AUTH_MODE || 'local') as 'local' | 'cognito';
export const COGNITO_REGION = import.meta.env.VITE_COGNITO_REGION || 'ap-south-1';
export const COGNITO_USER_POOL_ID = import.meta.env.VITE_COGNITO_USER_POOL_ID || '';
export const COGNITO_CLIENT_ID = import.meta.env.VITE_COGNITO_CLIENT_ID || '';

export const isCognitoEnabled = (): boolean =>
  AUTH_MODE === 'cognito' && Boolean(COGNITO_CLIENT_ID) && Boolean(COGNITO_REGION);

const ENDPOINT = () => `https://cognito-idp.${COGNITO_REGION}.amazonaws.com/`;

interface CognitoErrorBody {
  __type?: string;
  message?: string;
}

export class CognitoAuthError extends Error {
  code: string;
  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

async function callCognito<T>(target: string, body: Record<string, unknown>): Promise<T> {
  if (!COGNITO_CLIENT_ID) {
    throw new CognitoAuthError('CONFIG_ERROR', 'Cognito App Client ID is not configured.');
  }
  const resp = await fetch(ENDPOINT(), {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-amz-json-1.1',
      'X-Amz-Target': `AWSCognitoIdentityProviderService.${target}`,
    },
    body: JSON.stringify(body),
  });

  const data = (await resp.json().catch(() => ({}))) as T & CognitoErrorBody;
  if (!resp.ok) {
    const rawType = data.__type || 'CognitoError';
    const code = rawType.includes('#') ? rawType.split('#').pop() || rawType : rawType;
    throw new CognitoAuthError(code, data.message || `Authentication request failed (${code}).`);
  }
  return data;
}

function decodeJwtPayload(token: string): Record<string, unknown> {
  const parts = token.split('.');
  if (parts.length !== 3) throw new Error('Malformed JWT token');
  const b64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
  const padded = b64 + '='.repeat((4 - (b64.length % 4)) % 4);
  return JSON.parse(atob(padded)) as Record<string, unknown>;
}

const ROLE_PRECEDENCE: UserRole[] = ['admin', 'verifier', 'institution', 'donor', 'requester'];
const SELF_ASSIGNABLE: Set<string> = new Set(['requester', 'donor', 'institution']);

export function userProfileFromIdToken(idToken: string): UserProfile {
  const claims = decodeJwtPayload(idToken);
  const groups = (Array.isArray(claims['cognito:groups']) ? claims['cognito:groups'] : []).map((g) =>
    String(g).toLowerCase()
  );
  let role: UserRole = 'requester';
  const groupMatch = ROLE_PRECEDENCE.find((r) => groups.includes(r));
  if (groupMatch) {
    role = groupMatch;
  } else {
    const customRole = String(claims['custom:role'] || '').toLowerCase();
    if (SELF_ASSIGNABLE.has(customRole)) {
      role = customRole as UserRole;
    }
  }

  return {
    userId: String(claims.sub || ''),
    email: String(claims.email || ''),
    fullName: String(claims.name || claims.email || 'BloodBridge User'),
    role,
    status: 'active',
    city: 'Gorakhpur',
    district: 'Gorakhpur',
    institutionId: claims['custom:institution_id'] ? String(claims['custom:institution_id']) : null,
  };
}

interface InitiateAuthResult {
  AuthenticationResult?: {
    IdToken: string;
    AccessToken: string;
    RefreshToken?: string;
    ExpiresIn: number;
  };
  ChallengeName?: string;
}

export async function cognitoSignIn(email: string, password: string): Promise<{
  idToken: string;
  refreshToken: string | null;
  user: UserProfile;
}> {
  const res = await callCognito<InitiateAuthResult>('InitiateAuth', {
    AuthFlow: 'USER_PASSWORD_AUTH',
    ClientId: COGNITO_CLIENT_ID,
    AuthParameters: {
      USERNAME: email.trim().toLowerCase(),
      PASSWORD: password,
    },
  });
  if (!res.AuthenticationResult?.IdToken) {
    throw new CognitoAuthError(
      res.ChallengeName || 'AUTH_CHALLENGE',
      res.ChallengeName === 'NEW_PASSWORD_REQUIRED'
        ? 'This account requires a password reset before signing in.'
        : 'Sign-in did not return a session token.'
    );
  }
  const idToken = res.AuthenticationResult.IdToken;
  return {
    idToken,
    refreshToken: res.AuthenticationResult.RefreshToken || null,
    user: userProfileFromIdToken(idToken),
  };
}

export async function cognitoRefreshSession(refreshToken: string): Promise<{
  idToken: string;
  user: UserProfile;
}> {
  const res = await callCognito<InitiateAuthResult>('InitiateAuth', {
    AuthFlow: 'REFRESH_TOKEN_AUTH',
    ClientId: COGNITO_CLIENT_ID,
    AuthParameters: {
      REFRESH_TOKEN: refreshToken,
    },
  });
  if (!res.AuthenticationResult?.IdToken) {
    throw new CognitoAuthError('REFRESH_FAILED', 'Session expired. Please sign in again.');
  }
  const idToken = res.AuthenticationResult.IdToken;
  return { idToken, user: userProfileFromIdToken(idToken) };
}

export async function cognitoSignUp(payload: {
  email: string;
  password: string;
  fullName: string;
  role: UserRole;
}): Promise<{ userConfirmed: boolean; userSub: string }> {
  const res = await callCognito<{ UserConfirmed?: boolean; UserSub?: string }>('SignUp', {
    ClientId: COGNITO_CLIENT_ID,
    Username: payload.email.trim().toLowerCase(),
    Password: payload.password,
    UserAttributes: [
      { Name: 'email', Value: payload.email.trim().toLowerCase() },
      { Name: 'name', Value: payload.fullName.trim() },
      { Name: 'custom:role', Value: payload.role },
    ],
  });
  return {
    userConfirmed: Boolean(res.UserConfirmed),
    userSub: res.UserSub || '',
  };
}

export async function cognitoConfirmSignUp(email: string, code: string): Promise<void> {
  await callCognito('ConfirmSignUp', {
    ClientId: COGNITO_CLIENT_ID,
    Username: email.trim().toLowerCase(),
    ConfirmationCode: code.trim(),
  });
}

export async function cognitoResendCode(email: string): Promise<void> {
  await callCognito('ResendConfirmationCode', {
    ClientId: COGNITO_CLIENT_ID,
    Username: email.trim().toLowerCase(),
  });
}
