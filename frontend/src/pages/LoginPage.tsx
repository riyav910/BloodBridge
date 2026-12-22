import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowRight, Droplets, Loader2, ShieldCheck } from 'lucide-react';
import { authApi, userApi } from '@/services/api';
import {
  CognitoAuthError,
  cognitoConfirmSignUp,
  cognitoResendCode,
  cognitoSignIn,
  isCognitoEnabled,
} from '@/services/cognito';
import { useAuthStore } from '@/store/authStore';
import { Button, Card, Input, Badge } from '@/components/ui/primitives';
import { MedicalDisclaimerBanner } from '@/components/status/StatusIndicators';

export const LoginPage: React.FC = () => {
  const navigate = useNavigate();
  const { setSession, homePathForRole } = useAuthStore();
  const cognitoMode = isCognitoEnabled();

  const [email, setEmail] = useState(cognitoMode ? '' : 'requester@bloodbridge.org');
  const [password, setPassword] = useState(cognitoMode ? '' : 'Password@123');
  const [needsConfirm, setNeedsConfirm] = useState(false);
  const [otp, setOtp] = useState('');
  const [info, setInfo] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const demoQuery = useQuery({
    queryKey: ['demo-accounts'],
    queryFn: authApi.demoAccounts,
    enabled: !cognitoMode,
  });

  const handleLogin = async (targetEmail = email, targetPassword = password) => {
    setError('');
    setInfo('');
    setLoading(true);
    try {
      if (cognitoMode) {
        const res = await cognitoSignIn(targetEmail, targetPassword);
        setSession(res.idToken, res.user, res.refreshToken);
        // Ensure DynamoDB profile & default consent rows exist for this Cognito identity
        const synced = await userApi.syncProfile().catch(() => res.user);
        setSession(res.idToken, synced, res.refreshToken);
        navigate(homePathForRole(synced.role));
      } else {
        const resp = await authApi.login(targetEmail, targetPassword);
        setSession(resp.accessToken, resp.user);
        navigate(homePathForRole(resp.user.role));
      }
    } catch (err) {
      if (err instanceof CognitoAuthError && err.code === 'UserNotConfirmedException') {
        setNeedsConfirm(true);
        setInfo('Please verify your email address with the confirmation code sent to your inbox.');
      } else {
        setError(err instanceof Error ? err.message : 'Unable to sign in.');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleConfirm = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await cognitoConfirmSignUp(email, otp);
      setNeedsConfirm(false);
      setOtp('');
      setInfo('Email verified! Signing you in...');
      await handleLogin(email, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Invalid verification code.');
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-clinical-surface flex flex-col items-center justify-center p-5">
      <Link to="/" className="flex items-center gap-2.5 mb-6">
        <div className="h-9 w-9 rounded-xl bg-brand-600 text-white flex items-center justify-center shadow-soft">
          <Droplets className="h-5 w-5" />
        </div>
        <span className="font-bold text-lg text-slate-900">BloodBridge</span>
      </Link>

      <div className={`w-full ${cognitoMode ? 'max-w-md' : 'max-w-4xl grid md:grid-cols-12 gap-6 items-start'}`}>
        <Card className={`${cognitoMode ? '' : 'md:col-span-7'} p-6 sm:p-8 space-y-5 shadow-card`}>
          <div>
            <div className="flex items-center justify-between gap-2">
              <h1 className="text-xl font-semibold text-slate-900">Sign in to BloodBridge</h1>
              {cognitoMode && (
                <Badge tone="teal">
                  <ShieldCheck className="h-3 w-3" /> AWS Cognito
                </Badge>
              )}
            </div>
            <p className="text-sm text-slate-500 mt-1">
              {needsConfirm
                ? `Enter the 6-digit verification code emailed to ${email}.`
                : 'Access your role-based coordination workspace.'}
            </p>
          </div>

          {info && (
            <div className="rounded-lg bg-brand-50 border border-brand-200 px-3.5 py-2.5 text-xs text-brand-800">
              {info}
            </div>
          )}

          {error && (
            <div className="rounded-lg bg-red-50 border border-red-200 px-3.5 py-2.5 text-xs text-red-700">
              {error}
            </div>
          )}

          {needsConfirm ? (
            <form className="space-y-4" onSubmit={handleConfirm}>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Verification code</label>
                <Input
                  required
                  value={otp}
                  onChange={(e) => setOtp(e.target.value)}
                  placeholder="123456"
                  className="font-mono tracking-widest"
                />
              </div>
              <Button type="submit" className="w-full" size="lg" disabled={loading}>
                {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                Verify & Sign In
              </Button>
              <div className="flex items-center justify-between text-xs text-slate-500">
                <button
                  type="button"
                  onClick={() => void cognitoResendCode(email).then(() => setInfo('New verification code sent.'))}
                  className="text-brand-700 font-medium hover:underline"
                >
                  Resend code
                </button>
                <button type="button" onClick={() => setNeedsConfirm(false)} className="hover:underline">
                  Back to sign in
                </button>
              </div>
            </form>
          ) : (
            <form
              className="space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                void handleLogin();
              }}
            >
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Email address</label>
                <Input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@organization.org"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Password</label>
                <Input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </div>
              <Button type="submit" className="w-full" size="lg" disabled={loading}>
                {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                Sign In
              </Button>
            </form>
          )}

          <p className="text-xs text-slate-500 text-center">
            Need a new account?{' '}
            <Link to="/register" className="text-brand-700 font-medium hover:underline">
              Create one here
            </Link>
          </p>
          <MedicalDisclaimerBanner compact />
        </Card>

        {/* Quick 1-click Demo Role Switcher (local dev mode only) */}
        {!cognitoMode && (
          <Card className="md:col-span-5 p-6 space-y-4">
            <div className="space-y-1">
              <Badge tone="teal">Instant Role Preview</Badge>
              <h2 className="text-sm font-semibold text-slate-900 pt-1">Synthetic Demo Accounts</h2>
              <p className="text-xs text-slate-500">
                One-click sign-in across all 5 distinct user roles in Gorakhpur synthetic dataset.
              </p>
            </div>
            <div className="space-y-2">
              {(demoQuery.data?.accounts || []).map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  disabled={loading}
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword(demoQuery.data?.password || 'Password@123');
                    void handleLogin(acc.email, demoQuery.data?.password || 'Password@123');
                  }}
                  className="w-full text-left px-3.5 py-2.5 rounded-xl border border-clinical-border hover:border-brand-300 hover:bg-brand-50/50 transition-colors flex items-center justify-between gap-2"
                >
                  <div>
                    <div className="text-xs font-semibold text-slate-900">{acc.label}</div>
                    <div className="text-[11px] text-slate-500 font-mono">{acc.email}</div>
                  </div>
                  <ArrowRight className="h-3.5 w-3.5 text-brand-600 shrink-0" />
                </button>
              ))}
            </div>
          </Card>
        )}
      </div>
    </div>
  );
};
