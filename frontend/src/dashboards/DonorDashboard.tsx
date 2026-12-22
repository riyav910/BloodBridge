import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bell,
  CheckCircle2,
  HeartHandshake,
  Lock,
  MapPin,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import { BloodGroupChip, MedicalDisclaimerBanner, UrgencyBadge } from '@/components/status/StatusIndicators';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  MetricTile,
  Select,
  Switch,
} from '@/components/ui/primitives';
import { donorApi, userApi } from '@/services/api';
import { BLOOD_GROUPS, formatDeadline, formatRelativeTime } from '@/lib/utils';
import type { BloodGroup } from '@/types/domain';

export const DonorDashboard: React.FC = () => {
  const qc = useQueryClient();
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const profileQuery = useQuery({
    queryKey: ['donor-profile'],
    queryFn: donorApi.profile,
    retry: false,
  });
  const notifsQuery = useQuery({
    queryKey: ['donor-notifications'],
    queryFn: donorApi.notifications,
  });
  const consentsQuery = useQuery({
    queryKey: ['my-consents'],
    queryFn: userApi.consents,
  });

  const [radius, setRadius] = useState(18);
  const [bloodGroup, setBloodGroup] = useState<BloodGroup>('O-');
  const [city, setCity] = useState('Gorakhpur');

  useEffect(() => {
    if (profileQuery.data) {
      setRadius(profileQuery.data.notificationRadiusKm);
      setBloodGroup(profileQuery.data.bloodGroup);
      setCity(profileQuery.data.city);
    }
  }, [profileQuery.data]);

  const availMutation = useMutation({
    mutationFn: donorApi.setAvailability,
    onSuccess: (updated) => {
      setFeedback({
        type: 'ok',
        text: `Emergency availability set to ${updated.availability ? 'Active (Opted In)' : 'Paused'}.`,
      });
      void qc.invalidateQueries({ queryKey: ['donor-profile'] });
    },
    onError: (err: Error) => setFeedback({ type: 'err', text: err.message }),
  });

  const prefsMutation = useMutation({
    mutationFn: donorApi.updatePreferences,
    onSuccess: () => {
      setFeedback({ type: 'ok', text: 'Notification radius updated.' });
      void qc.invalidateQueries({ queryKey: ['donor-profile'] });
    },
  });

  const createProfileMutation = useMutation({
    mutationFn: donorApi.upsertProfile,
    onSuccess: () => {
      setFeedback({ type: 'ok', text: 'Donor profile saved.' });
      void qc.invalidateQueries({ queryKey: ['donor-profile'] });
    },
  });

  const respondMutation = useMutation({
    mutationFn: donorApi.respond,
    onSuccess: (res: { matchStatus: string; notice: string }) => {
      setFeedback({ type: 'ok', text: `Response recorded (${res.matchStatus}). ${res.notice}` });
      void qc.invalidateQueries({ queryKey: ['donor-notifications'] });
      void qc.invalidateQueries({ queryKey: ['donor-profile'] });
    },
    onError: (err: Error) => setFeedback({ type: 'err', text: err.message }),
  });

  const consentMutation = useMutation({
    mutationFn: ({ purpose, granted }: { purpose: 'emergency_notifications' | 'location_matching' | 'analytics_anonymised'; granted: boolean }) =>
      userApi.updateConsent(purpose, granted),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['my-consents'] });
      void qc.invalidateQueries({ queryKey: ['donor-profile'] });
    },
  });

  const profile = profileQuery.data;
  const notifs = notifsQuery.data || [];
  const pendingNotifs = notifs.filter((n) => !n.response && n.deliveryStatus !== 'WITHDRAWN');

  return (
    <AppShell
      title="Voluntary Donor Portal"
      subtitle="Control your availability, notification radius, explicit consents, and targeted emergency alerts."
    >
      <MedicalDisclaimerBanner compact />

      {feedback && (
        <div
          className={`rounded-xl px-4 py-3 text-xs border flex items-center justify-between ${
            feedback.type === 'ok'
              ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
              : 'bg-red-50 text-red-700 border-red-200'
          }`}
        >
          <span>{feedback.text}</span>
          <button onClick={() => setFeedback(null)} className="underline">Dismiss</button>
        </div>
      )}

      {!profile && !profileQuery.isLoading ? (
        <Card className="p-6 max-w-xl">
          <h2 className="text-base font-semibold text-slate-900">Complete your voluntary donor profile</h2>
          <p className="text-xs text-slate-500 mt-1 mb-4">
            Blood group is self-reported and exact home coordinates are never shared with requesters.
          </p>
          <div className="grid sm:grid-cols-2 gap-3 mb-4">
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Self-Reported Blood Group</label>
              <Select value={bloodGroup} onChange={(e) => setBloodGroup(e.target.value as BloodGroup)}>
                {BLOOD_GROUPS.map((g) => <option key={g} value={g}>{g}</option>)}
              </Select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">City</label>
              <Input value={city} onChange={(e) => setCity(e.target.value)} />
            </div>
          </div>
          <Button
            onClick={() =>
              createProfileMutation.mutate({
                bloodGroup,
                city,
                district: city,
                lat: 26.7621,
                lon: 83.3742,
                notificationRadiusKm: radius,
                availability: true,
              })
            }
          >
            Save Donor Profile
          </Button>
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <MetricTile
              label="Blood Group"
              value={profile?.bloodGroup || '—'}
              subtext="Self-reported"
              icon={<HeartHandshake className="h-4 w-4" />}
              accent="teal"
            />
            <MetricTile
              label="Availability"
              value={profile?.availability ? 'Active' : 'Paused'}
              subtext={profile?.activeCoordinationRequestId ? `Reserved: ${profile.activeCoordinationRequestId}` : 'No active lock'}
              icon={<CheckCircle2 className="h-4 w-4" />}
              accent={profile?.availability ? 'green' : 'slate'}
            />
            <MetricTile
              label="Pending Alerts"
              value={pendingNotifs.length}
              subtext="Targeted outreach only"
              icon={<Bell className="h-4 w-4" />}
              accent="amber"
            />
            <MetricTile
              label="Location Cell"
              value={profile?.locationCell || '—'}
              subtext={`Radius: ${profile?.notificationRadiusKm || 0} km`}
              icon={<MapPin className="h-4 w-4" />}
              accent="slate"
            />
          </div>

          <div className="grid lg:grid-cols-12 gap-6 items-start">
            {/* Incoming Verified Notifications */}
            <Card className="lg:col-span-7">
              <CardHeader>
                <CardTitle>Incoming Verified Requests</CardTitle>
                <Badge tone="teal">{notifs.length} total alerts</Badge>
              </CardHeader>
              <div className="divide-y divide-slate-100">
                {notifs.map((n) => (
                  <div key={n.notificationId} className="p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <BloodGroupChip group={n.bloodGroup} component={n.component} />
                        <UrgencyBadge urgency={n.urgency} />
                      </div>
                      <Badge
                        tone={
                          n.deliveryStatus === 'WITHDRAWN'
                            ? 'neutral'
                            : n.response === 'accepted'
                              ? 'green'
                              : n.response === 'declined'
                                ? 'neutral'
                                : 'teal'
                        }
                      >
                        {n.response ? n.response.toUpperCase() : n.deliveryStatus}
                      </Badge>
                    </div>
                    <div className="text-sm font-medium text-slate-900">{n.institutionName}</div>
                    <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500">
                      <span>{n.quantityUnits} unit(s) needed</span>
                      <span>~{n.approxDistanceKm} km away</span>
                      <span>{formatDeadline(n.requiredBy)}</span>
                      <span>Received {formatRelativeTime(n.createdAt)}</span>
                    </div>
                    {!n.response && n.deliveryStatus !== 'WITHDRAWN' && (
                      <div className="flex items-center gap-2 pt-1">
                        <Button
                          size="sm"
                          disabled={respondMutation.isPending}
                          onClick={() =>
                            respondMutation.mutate({
                              requestId: n.requestId,
                              notificationId: n.notificationId,
                              decision: 'accept',
                            })
                          }
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" /> I Can Coordinate
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={respondMutation.isPending}
                          onClick={() =>
                            respondMutation.mutate({
                              requestId: n.requestId,
                              notificationId: n.notificationId,
                              decision: 'decline',
                            })
                          }
                        >
                          <XCircle className="h-3.5 w-3.5" /> Decline
                        </Button>
                      </div>
                    )}
                  </div>
                ))}
                {notifs.length === 0 && (
                  <div className="p-8 text-center text-sm text-slate-500">
                    No targeted requests right now. BloodBridge only notifies you for nearby verified matches.
                  </div>
                )}
              </div>
            </Card>

            {/* Availability, Radius & Privacy Consent Controls */}
            <div className="lg:col-span-5 space-y-5">
              <Card>
                <CardHeader>
                  <CardTitle>Availability & Preferences</CardTitle>
                  <Switch
                    checked={Boolean(profile?.availability)}
                    onChange={(checked) => availMutation.mutate(checked)}
                    disabled={availMutation.isPending}
                    label="Toggle availability"
                  />
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-slate-700">Notification radius</span>
                      <span className="font-mono font-semibold text-brand-700">{radius} km</span>
                    </div>
                    <input
                      type="range"
                      min={2}
                      max={50}
                      value={radius}
                      onChange={(e) => setRadius(Number(e.target.value))}
                      className="w-full accent-brand-600"
                    />
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => prefsMutation.mutate({ notificationRadiusKm: radius })}
                    >
                      Save Radius Preference
                    </Button>
                  </div>
                  <div className="rounded-xl bg-slate-50 border border-slate-200/70 p-3 text-xs text-slate-600 flex items-start gap-2">
                    <Lock className="h-4 w-4 text-brand-600 shrink-0 mt-0.5" />
                    Your phone number, email, and exact home coordinates are never exposed to requesters.
                  </div>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Privacy & Consent Controls</CardTitle>
                  <ShieldCheck className="h-4 w-4 text-brand-600" />
                </CardHeader>
                <CardContent className="space-y-3">
                  {(consentsQuery.data || []).map((c) => {
                    const labels: Record<string, { title: string; desc: string }> = {
                      emergency_notifications: {
                        title: 'Emergency Outreach Alerts',
                        desc: 'Receive targeted verified blood requests within your chosen radius.',
                      },
                      location_matching: {
                        title: 'Coarse Location Matching',
                        desc: 'Index your ~5 km geohash cell (never exact address) for proximity discovery.',
                      },
                      analytics_anonymised: {
                        title: 'Anonymised Network Analytics',
                        desc: 'Contribute aggregate counts to regional shortage forecasting.',
                      },
                    };
                    const meta = labels[c.purpose];
                    return (
                      <div key={c.purpose} className="flex items-start justify-between gap-3 py-2 border-b last:border-b-0 border-slate-100">
                        <div>
                          <div className="text-xs font-semibold text-slate-900">{meta?.title}</div>
                          <div className="text-[11px] text-slate-500 mt-0.5">{meta?.desc}</div>
                        </div>
                        <Switch
                          checked={c.granted}
                          onChange={(granted) => consentMutation.mutate({ purpose: c.purpose, granted })}
                          label={meta?.title}
                        />
                      </div>
                    );
                  })}
                </CardContent>
              </Card>
            </div>
          </div>
        </>
      )}
    </AppShell>
  );
};
