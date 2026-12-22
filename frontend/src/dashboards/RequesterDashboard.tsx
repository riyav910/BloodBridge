import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  MapPin,
  Plus,
  RefreshCw,
  Shield,
  XCircle,
} from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import { GeospatialMap } from '@/components/maps/GeospatialMap';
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
  Input,
  MetricTile,
  Select,
  Textarea,
} from '@/components/ui/primitives';
import { geoApi, institutionsApi, requestsApi } from '@/services/api';
import { BLOOD_GROUPS, COMPONENT_TYPES, formatDeadline, formatRelativeTime } from '@/lib/utils';
import type { BloodGroup, ComponentType, RequestUrgency } from '@/types/domain';

export const RequesterDashboard: React.FC = () => {
  const qc = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);

  const [institutionId, setInstitutionId] = useState('inst_gkp_01');
  const [bloodGroup, setBloodGroup] = useState<BloodGroup>('O-');
  const [component, setComponent] = useState<ComponentType>('RBC');
  const [quantityUnits, setQuantityUnits] = useState(2);
  const [urgency, setUrgency] = useState<RequestUrgency>('critical');
  const [searchRadiusKm, setSearchRadiusKm] = useState(15);
  const [clinicalNotes, setClinicalNotes] = useState('');
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const requestsQuery = useQuery({
    queryKey: ['requests'],
    queryFn: () => requestsApi.list(),
  });
  const institutionsQuery = useQuery({
    queryKey: ['institutions-nearby'],
    queryFn: () => institutionsApi.nearby({ radiusKm: 50 }),
  });
  const geoQuery = useQuery({
    queryKey: ['geo-overview', 25],
    queryFn: () => geoApi.overview({ radiusKm: 25 }),
  });

  const requests = requestsQuery.data || [];
  const activeRequest = requests.find((r) => r.requestId === selectedId) || requests[0];

  const matchesQuery = useQuery({
    queryKey: ['request-matches', activeRequest?.requestId],
    queryFn: () => requestsApi.matches(activeRequest!.requestId),
    enabled: Boolean(activeRequest?.requestId),
  });

  const createMutation = useMutation({
    mutationFn: requestsApi.create,
    onSuccess: (created) => {
      setFeedback({
        type: 'ok',
        text: `Request ${created.requestId} submitted (${created.flagged ? 'flagged as potential duplicate — ' : ''}awaiting institutional verification).`,
      });
      setShowForm(false);
      setClinicalNotes('');
      setSelectedId(created.requestId);
      void qc.invalidateQueries({ queryKey: ['requests'] });
    },
    onError: (err: Error) => setFeedback({ type: 'err', text: err.message }),
  });

  const cancelMutation = useMutation({
    mutationFn: requestsApi.cancel,
    onSuccess: (updated) => {
      setFeedback({
        type: 'ok',
        text: `Request ${updated.requestId} cancelled and outstanding notifications withdrawn.`,
      });
      void qc.invalidateQueries({ queryKey: ['requests'] });
      void qc.invalidateQueries({ queryKey: ['request-matches'] });
    },
    onError: (err: Error) => setFeedback({ type: 'err', text: err.message }),
  });

  const awaiting = requests.filter((r) => r.status === 'PENDING_VERIFICATION' || r.status === 'UNDER_VERIFICATION').length;
  const active = requests.filter((r) => ['VERIFIED', 'MATCHING', 'RESPONSES_RECEIVED', 'COORDINATION_IN_PROGRESS'].includes(r.status)).length;
  const fulfilled = requests.filter((r) => r.status === 'FULFILLED').length;

  return (
    <AppShell
      title="Patient Attendant Portal"
      subtitle="Submit verified blood requirements, monitor matching progress, and view licensed blood-bank responses."
      actions={
        <Button size="sm" onClick={() => setShowForm((v) => !v)}>
          <Plus className="h-4 w-4" /> New Blood Request
        </Button>
      }
    >
      <MedicalDisclaimerBanner compact />

      {feedback && (
        <div
          className={`rounded-xl px-4 py-3 text-xs border flex items-center justify-between gap-2 ${
            feedback.type === 'ok'
              ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
              : 'bg-red-50 text-red-700 border-red-200'
          }`}
        >
          <span>{feedback.text}</span>
          <button onClick={() => setFeedback(null)} className="text-xs underline shrink-0">
            Dismiss
          </button>
        </div>
      )}

      {/* KPI Row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricTile label="Total Requests" value={requests.length} icon={<Activity className="h-4 w-4" />} accent="slate" />
        <MetricTile label="Awaiting Verification" value={awaiting} icon={<Clock className="h-4 w-4" />} accent="amber" />
        <MetricTile label="Active Coordination" value={active} icon={<RefreshCw className="h-4 w-4" />} accent="teal" />
        <MetricTile label="Fulfilled" value={fulfilled} icon={<CheckCircle2 className="h-4 w-4" />} accent="green" />
      </div>

      {/* Create Request Drawer */}
      {showForm && (
        <Card className="border-brand-200 shadow-card">
          <CardHeader>
            <CardTitle>Submit Emergency Blood Requirement</CardTitle>
            <Badge tone="amber">Mandatory institutional verification before donor outreach</Badge>
          </CardHeader>
          <CardContent>
            <form
              className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4"
              onSubmit={(e) => {
                e.preventDefault();
                createMutation.mutate({
                  institutionId,
                  bloodGroup,
                  component,
                  quantityUnits,
                  urgency,
                  searchRadiusKm,
                  clinicalNotes,
                });
              }}
            >
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Participating Hospital / Blood Bank</label>
                <Select value={institutionId} onChange={(e) => setInstitutionId(e.target.value)}>
                  {(institutionsQuery.data || []).map((inst) => (
                    <option key={inst.institutionId} value={inst.institutionId}>
                      {inst.name} ({inst.distanceKm} km)
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Blood Group</label>
                <Select value={bloodGroup} onChange={(e) => setBloodGroup(e.target.value as BloodGroup)}>
                  {BLOOD_GROUPS.map((bg) => (
                    <option key={bg} value={bg}>{bg}</option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Blood Component</label>
                <Select value={component} onChange={(e) => setComponent(e.target.value as ComponentType)}>
                  {COMPONENT_TYPES.map((c) => (
                    <option key={c.value} value={c.value}>{c.label}</option>
                  ))}
                </Select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Quantity (Units)</label>
                <Input type="number" min={1} max={20} value={quantityUnits} onChange={(e) => setQuantityUnits(Number(e.target.value))} />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Urgency</label>
                <Select value={urgency} onChange={(e) => setUrgency(e.target.value as RequestUrgency)}>
                  <option value="critical">Critical (Immediate)</option>
                  <option value="urgent">Urgent (Within 12h)</option>
                  <option value="standard">Standard (Planned)</option>
                </Select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700 mb-1.5">Initial Search Radius (km)</label>
                <Input type="number" min={2} max={50} value={searchRadiusKm} onChange={(e) => setSearchRadiusKm(Number(e.target.value))} />
              </div>
              <div className="sm:col-span-2 lg:col-span-3">
                <label className="block text-xs font-medium text-slate-700 mb-1.5">
                  Coordination Note (do NOT enter full patient medical records)
                </label>
                <Textarea
                  rows={2}
                  value={clinicalNotes}
                  onChange={(e) => setClinicalNotes(e.target.value)}
                  placeholder="Optional brief institutional reference or requisition number..."
                />
              </div>
              <div className="sm:col-span-2 lg:col-span-3 flex items-center justify-end gap-2">
                <Button type="button" variant="outline" onClick={() => setShowForm(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={createMutation.isPending}>
                  {createMutation.isPending ? 'Submitting...' : 'Submit for Institutional Verification'}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {/* Main Split View: Request List + Detail */}
      <div className="grid lg:grid-cols-12 gap-6 items-start">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Your Requests</CardTitle>
            <span className="text-xs text-slate-500">{requests.length} tracked</span>
          </CardHeader>
          <div className="divide-y divide-slate-100 max-h-[540px] overflow-y-auto">
            {requests.map((req) => {
              const selected = activeRequest?.requestId === req.requestId;
              return (
                <button
                  key={req.requestId}
                  type="button"
                  onClick={() => setSelectedId(req.requestId)}
                  className={`w-full text-left p-4 transition-colors space-y-2 ${
                    selected ? 'bg-brand-50/60 border-l-4 border-l-brand-600' : 'hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <BloodGroupChip group={req.bloodGroup} component={req.component} />
                    <UrgencyBadge urgency={req.urgency} />
                  </div>
                  <div className="text-sm font-medium text-slate-900 truncate">{req.institutionName}</div>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <RequestStatusBadge status={req.status} />
                    <span className="text-[11px] text-slate-500">
                      {req.quantityUnits} unit(s) · {formatDeadline(req.requiredBy)}
                    </span>
                  </div>
                  {req.flagged && (
                    <div className="flex items-center gap-1.5 text-[11px] text-amber-700">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" /> Flagged for verifier review
                    </div>
                  )}
                </button>
              );
            })}
            {requests.length === 0 && (
              <div className="p-8 text-center text-sm text-slate-500">
                No requests submitted yet. Click &ldquo;New Blood Request&rdquo; to begin.
              </div>
            )}
          </div>
        </Card>

        <div className="lg:col-span-7 space-y-5">
          {activeRequest && (
            <Card>
              <CardHeader className="flex-wrap">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <CardTitle>{activeRequest.requestId}</CardTitle>
                    <RequestStatusBadge status={activeRequest.status} />
                  </div>
                  <p className="text-xs text-slate-500 inline-flex items-center gap-1">
                    <Building2 className="h-3.5 w-3.5" /> {activeRequest.institutionName} · Created{' '}
                    {formatRelativeTime(activeRequest.createdAt)}
                  </p>
                </div>
                {!['FULFILLED', 'CANCELLED', 'EXPIRED'].includes(activeRequest.status) && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => cancelMutation.mutate(activeRequest.requestId)}
                    disabled={cancelMutation.isPending}
                  >
                    <XCircle className="h-3.5 w-3.5 text-red-600" /> Cancel Request
                  </Button>
                )}
              </CardHeader>
              <CardContent className="space-y-5">
                <RequestLifecycleTimeline status={activeRequest.status} />

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-slate-50 rounded-xl p-3.5 border border-slate-200/70">
                  <div>
                    <div className="text-[10px] uppercase tracking-wider text-slate-500">Required</div>
                    <div className="text-sm font-semibold text-slate-900 mt-0.5">
                      {activeRequest.bloodGroup} · {activeRequest.component}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase tracking-wider text-slate-500">Quantity</div>
                    <div className="text-sm font-semibold text-slate-900 mt-0.5">
                      {activeRequest.quantityUnits} unit(s)
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase tracking-wider text-slate-500">Ranked Matches</div>
                    <div className="text-sm font-semibold text-brand-700 mt-0.5">
                      {activeRequest.matchedCount} candidate(s)
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] uppercase tracking-wider text-slate-500">Accepted</div>
                    <div className="text-sm font-semibold text-emerald-700 mt-0.5">
                      {activeRequest.acceptedCount} donor(s)
                    </div>
                  </div>
                </div>

                {/* Verified Institution Responses */}
                {(activeRequest.institutionResponses || []).length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Verified Blood-Bank Responses
                    </h4>
                    {(activeRequest.institutionResponses || []).map((resp) => (
                      <div
                        key={resp.responseId}
                        className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-3 flex items-center justify-between gap-3 text-xs"
                      >
                        <div>
                          <div className="font-semibold text-emerald-900">{resp.institutionName}</div>
                          <div className="text-emerald-700 mt-0.5">{resp.note || 'Stock confirmed for review'}</div>
                        </div>
                        <Badge tone={resp.canFulfill ? 'green' : 'amber'}>
                          {resp.availableUnits} unit(s) reported
                        </Badge>
                      </div>
                    ))}
                  </div>
                )}

                {/* Anonymised Donor Coordination Table */}
                <div className="space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                      Anonymised Coordination Candidates
                    </h4>
                    <span className="inline-flex items-center gap-1 text-[11px] text-emerald-700">
                      <Shield className="h-3 w-3" /> Donor PII withheld
                    </span>
                  </div>

                  {matchesQuery.data?.matches && matchesQuery.data.matches.length > 0 ? (
                    <>
                      <div className="overflow-x-auto rounded-xl border border-clinical-border">
                        <table className="w-full text-xs">
                          <thead className="bg-slate-50 text-slate-500 border-b border-clinical-border">
                            <tr>
                              <th className="text-left px-3 py-2 font-medium">Alias</th>
                              <th className="text-left px-3 py-2 font-medium">Self-Reported</th>
                              <th className="text-left px-3 py-2 font-medium">Approx Dist</th>
                              <th className="text-left px-3 py-2 font-medium">Op. Score</th>
                              <th className="text-left px-3 py-2 font-medium">Status</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {matchesQuery.data.matches.map((m) => (
                              <tr key={m.matchId}>
                                <td className="px-3 py-2.5 font-mono font-medium text-slate-900">{m.donorAlias}</td>
                                <td className="px-3 py-2.5">{m.donorBloodGroup}</td>
                                <td className="px-3 py-2.5 inline-flex items-center gap-1 text-slate-600">
                                  <MapPin className="h-3 w-3" /> {m.distanceKm} km
                                </td>
                                <td className="px-3 py-2.5 font-mono text-brand-700 font-medium">
                                  {(m.score * 100).toFixed(0)}/100
                                </td>
                                <td className="px-3 py-2.5">
                                  <Badge
                                    tone={
                                      m.matchStatus === 'ACCEPTED'
                                        ? 'green'
                                        : m.matchStatus === 'NOTIFIED'
                                          ? 'teal'
                                          : 'neutral'
                                    }
                                  >
                                    {m.matchStatus}
                                  </Badge>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      <p className="text-[11px] text-slate-500">
                        Active screening rule: <span className="font-mono">{matchesQuery.data.ruleMetadata.rule_version}</span> —{' '}
                        {matchesQuery.data.ruleMetadata.policy}
                      </p>
                    </>
                  ) : (
                    <div className="rounded-xl border border-dashed border-slate-200 p-5 text-center text-xs text-slate-500">
                      Matching starts automatically once a licensed medical verifier approves this request.
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      </div>

      {/* Interactive Geospatial Intelligence Map */}
      {geoQuery.data && (
        <Card>
          <CardHeader>
            <CardTitle>Nearby Verified Blood Banks & Donor Availability Clusters</CardTitle>
            <span className="text-xs text-slate-500 font-mono">{geoQuery.data.provider}</span>
          </CardHeader>
          <CardContent>
            <GeospatialMap data={geoQuery.data} />
          </CardContent>
        </Card>
      )}
    </AppShell>
  );
};
