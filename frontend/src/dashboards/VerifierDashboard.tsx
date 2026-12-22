import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Expand,
  Play,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import {
  BloodGroupChip,
  MedicalDisclaimerBanner,
  RequestLifecycleTimeline,
  RequestStatusBadge,
  UrgencyBadge,
} from '@/components/status/StatusIndicators';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  MetricTile,
} from '@/components/ui/primitives';
import { requestsApi } from '@/services/api';
import { formatDeadline, formatRelativeTime } from '@/lib/utils';

export const VerifierDashboard: React.FC = () => {
  const qc = useQueryClient();
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const reqsQuery = useQuery({
    queryKey: ['verifier-requests'],
    queryFn: () => requestsApi.list(),
  });

  const actionMutation = useMutation({
    mutationFn: ({
      id,
      action,
      note,
    }: {
      id: string;
      action: 'start_review' | 'approve' | 'reject' | 'mark_coordination' | 'fulfill';
      note?: string;
    }) => requestsApi.verify(id, { action, note }),
    onSuccess: (updated) => {
      setFeedback({
        type: 'ok',
        text: `Request ${updated.requestId} transitioned to ${updated.status}${updated.matchedCount ? ` (${updated.matchedCount} candidates ranked)` : ''}.`,
      });
      void qc.invalidateQueries({ queryKey: ['verifier-requests'] });
    },
    onError: (err: Error) => setFeedback({ type: 'err', text: err.message }),
  });

  const expandMutation = useMutation({
    mutationFn: (id: string) => requestsApi.expandMatching(id, 10),
    onSuccess: (res: { requestId: string; searchRadiusKm: number; candidatesMatched: number }) => {
      setFeedback({
        type: 'ok',
        text: `Expanded search for ${res.requestId} to ${res.searchRadiusKm} km (${res.candidatesMatched} total candidates).`,
      });
      void qc.invalidateQueries({ queryKey: ['verifier-requests'] });
    },
    onError: (err: Error) => setFeedback({ type: 'err', text: err.message }),
  });

  const requests = reqsQuery.data || [];
  const pending = requests.filter((r) => ['PENDING_VERIFICATION', 'UNDER_VERIFICATION'].includes(r.status));
  const active = requests.filter((r) => ['VERIFIED', 'MATCHING', 'RESPONSES_RECEIVED', 'COORDINATION_IN_PROGRESS'].includes(r.status));
  const flagged = requests.filter((r) => r.flagged);

  return (
    <AppShell
      title="Medical Verifier Workspace"
      subtitle="Authorised clinical validation queue — distinct from general platform administration."
      actions={<Badge tone="teal"><ShieldCheck className="h-3.5 w-3.5" /> Clinical Authority</Badge>}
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

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricTile label="Verification Queue" value={pending.length} icon={<ClipboardCheck className="h-4 w-4" />} accent="amber" />
        <MetricTile label="Active Matching" value={active.length} icon={<Play className="h-4 w-4" />} accent="teal" />
        <MetricTile label="Flagged Duplicates" value={flagged.length} icon={<AlertTriangle className="h-4 w-4" />} accent="red" />
        <MetricTile label="Fulfilled" value={requests.filter((r) => r.status === 'FULFILLED').length} icon={<CheckCircle2 className="h-4 w-4" />} accent="green" />
      </div>

      {/* Verification Queue */}
      <Card>
        <CardHeader>
          <CardTitle>Institutional Verification Queue</CardTitle>
          <span className="text-xs text-slate-500">Approving emits BloodRequestVerified & triggers matching</span>
        </CardHeader>
        <CardContent className="space-y-4">
          {requests.map((req) => (
            <div
              key={req.requestId}
              className="rounded-2xl border border-clinical-border p-4 space-y-3 bg-white hover:border-brand-200 transition-colors"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-slate-700">{req.requestId}</span>
                  <BloodGroupChip group={req.bloodGroup} component={req.component} />
                  <UrgencyBadge urgency={req.urgency} />
                  <RequestStatusBadge status={req.status} />
                </div>
                <span className="text-xs text-slate-500">
                  {req.quantityUnits} unit(s) · {formatDeadline(req.requiredBy)} · {formatRelativeTime(req.createdAt)}
                </span>
              </div>

              <div className="text-sm font-medium text-slate-900">{req.institutionName}</div>
              {req.clinicalNotes && <p className="text-xs text-slate-600">{req.clinicalNotes}</p>}

              {req.flagged && (
                <div className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-2 text-xs text-amber-800 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>{req.flagReason || 'Flagged for duplicate review.'}</span>
                </div>
              )}

              <RequestLifecycleTimeline status={req.status} />

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="text-xs text-slate-500">
                  Search radius: <span className="font-mono font-semibold text-slate-700">{req.searchRadiusKm} km</span> · Matches:{' '}
                  <span className="font-semibold text-brand-700">{req.matchedCount}</span> · Accepted:{' '}
                  <span className="font-semibold text-emerald-700">{req.acceptedCount}</span>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {req.status === 'PENDING_VERIFICATION' && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => actionMutation.mutate({ id: req.requestId, action: 'start_review' })}
                    >
                      Start Review
                    </Button>
                  )}
                  {['PENDING_VERIFICATION', 'UNDER_VERIFICATION'].includes(req.status) && (
                    <>
                      <Button
                        size="sm"
                        onClick={() =>
                          actionMutation.mutate({
                            id: req.requestId,
                            action: 'approve',
                            note: 'Verified clinically; authorised matching workflow.',
                          })
                        }
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Verify & Launch Matching
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => actionMutation.mutate({ id: req.requestId, action: 'reject', note: 'Rejected during clinical verification.' })}
                      >
                        <XCircle className="h-3.5 w-3.5 text-red-600" /> Reject
                      </Button>
                    </>
                  )}
                  {['MATCHING', 'RESPONSES_RECEIVED', 'COORDINATION_IN_PROGRESS'].includes(req.status) && (
                    <>
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => expandMutation.mutate(req.requestId)}
                      >
                        <Expand className="h-3.5 w-3.5" /> Expand Radius (+10 km)
                      </Button>
                      <Button
                        size="sm"
                        onClick={() =>
                          actionMutation.mutate({
                            id: req.requestId,
                            action: 'fulfill',
                            note: 'Fulfilment confirmed by licensed institution.',
                          })
                        }
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Confirm Fulfilled
                      </Button>
                    </>
                  )}
                </div>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </AppShell>
  );
};
