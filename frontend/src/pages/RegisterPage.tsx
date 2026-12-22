import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Droplets, Loader2, ShieldCheck } from 'lucide-react';
import { authApi, userApi } from '@/services/api';
import {
  cognitoConfirmSignUp,
  cognitoResendCode,
  cognitoSignIn,
  cognitoSignUp,
  isCognitoEnabled,
} from '@/services/cognito';
import { useAuthStore } from '@/store/authStore';
import type { UserRole } from '@/types/domain';
import { Badge, Button, Card, Input, Select } from '@/components/ui/primitives';
import { MedicalDisclaimerBanner } from '@/components/status/StatusIndicators';

export const RegisterPage: React.FC = () => {
  const navigate = useNavigate();
  const { setSession, homePathForRole } = useAuthStore();
  const cognitoMode = isCognitoEnabled();

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<UserRole>('donor');
  const [city, setCity] = useState('Gorakhpur');
  const [awaitingCode, setAwaitingCode] = useState(false);
  const [otp, setOtp] = useState('');
  const [info, setInfo] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setInfo('');
    setLoading(true);
    try {
      if (cognitoMode) {
        const res = await cognitoSignUp({ fullName, email, password, role });
        if (res.userConfirmed) {
          const session = await cognitoSignIn(email, password);
          setSession(session.idToken, session.user, session.refreshToken);
          const synced = await userApi.syncProfile({ city, district: city }).catch(() => session.user);
          setSession(session.idToken, synced, session.refreshToken);
          navigate(homePathForRole(synced.role));
        } else {
          setAwaitingCode(true);
          setInfo(`We emailed a verification code to ${email}. Enter it below to activate your account.`);
        }
      } else {
        const resp = await authApi.register({
          fullName,
          email,
          password,
          role,
          city,
          district: city,
        });
        setSession(resp.accessToken, resp.user);
        navigate(homePathForRole(resp.user.role));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Registration failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleVerifyEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      await cognitoConfirmSignUp(email, otp);
      const session = await cognitoSignIn(email, password);
      setSession(session.idToken, session.user, session.refreshToken);
      const synced = await userApi.syncProfile({ city, district: city }).catch(() => session.user);
      setSession(session.idToken, synced, session.refreshToken);
      navigate(homePathForRole(synced.role));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Verification failed.');
    } finally {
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

      <Card className="w-full max-w-md p-6 sm:p-8 space-y-5 shadow-card">
        <div>
          <div className="flex items-center justify-between gap-2">
            <h1 className="text-xl font-semibold text-slate-900">
              {awaitingCode ? 'Verify your email' : 'Create your account'}
            </h1>
            {cognitoMode && (
              <Badge tone="teal">
                <ShieldCheck className="h-3 w-3" /> Cognito
              </Badge>
            )}
          </div>
          <p className="text-sm text-slate-500 mt-1">
            {awaitingCode
              ? 'Enter the confirmation code sent by AWS Cognito.'
              : 'Emergency notification consent remains opt-in and can be revoked anytime.'}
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

        {awaitingCode ? (
          <form className="space-y-4" onSubmit={handleVerifyEmail}>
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
              Confirm Email & Continue
            </Button>
            <button
              type="button"
              onClick={() => void cognitoResendCode(email).then(() => setInfo('A new confirmation code was sent.'))}
              className="w-full text-xs text-brand-700 font-medium hover:underline"
            >
              Resend verification code
            </button>
          </form>
        ) : (
          <form className="space-y-4" onSubmit={handleSubmit}>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">Full name</label>
              <Input required value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="e.g. Riya Verma" />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">Email address</label>
              <Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1.5">
                Password {cognitoMode ? '(8+ chars, upper, lower & number)' : '(min 8 chars)'}
              </label>
              <Input type="password" minLength={8} required value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Account role</label>
                <Select value={role} onChange={(e) => setRole(e.target.value as UserRole)}>
                  <option value="donor">Voluntary Donor</option>
                  <option value="requester">Patient Attendant</option>
                  <option value="institution">Blood Bank / Hospital</option>
                </Select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">City</label>
                <Input value={city} onChange={(e) => setCity(e.target.value)} />
              </div>
            </div>

            <Button type="submit" className="w-full" size="lg" disabled={loading}>
              {loading && <Loader2 className="h-4 w-4 animate-spin" />}
              Register Account
            </Button>
          </form>
        )}

        <p className="text-xs text-slate-500 text-center">
          Already registered?{' '}
          <Link to="/login" className="text-brand-700 font-medium hover:underline">
            Sign in
          </Link>
        </p>
        <MedicalDisclaimerBanner compact />
      </Card>
    </div>
  );
};
