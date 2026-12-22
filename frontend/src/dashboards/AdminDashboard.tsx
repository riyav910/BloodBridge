import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  AlertTriangle,
  Building2,
  CheckCircle2,
  Radio,
  ShieldAlert,
  Users,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AppShell } from '@/components/layout/AppShell';
import { GeospatialMap } from '@/components/maps/GeospatialMap';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  MetricTile,
} from '@/components/ui/primitives';
import { adminApi, geoApi } from '@/services/api';
import { formatRelativeTime } from '@/lib/utils';

export const AdminDashboard: React.FC = () => {
  const qc = useQueryClient();
  const [feedback, setFeedback] = useState<string | null>(null);

  const analyticsQuery = useQuery({
    queryKey: ['admin-analytics'],
    queryFn: adminApi.analytics,
  });
  const institutionsQuery = useQuery({
    queryKey: ['admin-institutions'],
    queryFn: adminApi.institutions,
  });
  const auditQuery = useQuery({
    queryKey: ['admin-audit'],
    queryFn: () => adminApi.auditEvents(25),
  });
  const eventsQuery = useQuery({
    queryKey: ['admin-events'],
    queryFn: adminApi.eventLog,
  });
  const geoQuery = useQuery({
    queryKey: ['admin-geo'],
    queryFn: () => geoApi.overview({ radiusKm: 30 }),
  });

  const approveMutation = useMutation({
    mutationFn: (id: string) => adminApi.approveInstitution(id, 'Licence verified by platform admin'),
    onSuccess: (inst) => {
      setFeedback(`Approved institution: ${inst.name}`);
      void qc.invalidateQueries({ queryKey: ['admin-institutions'] });
      void qc.invalidateQueries({ queryKey: ['admin-analytics'] });
      void qc.invalidateQueries({ queryKey: ['admin-audit'] });
    },
  });

  const suspendMutation = useMutation({
    mutationFn: (id: string) => adminApi.suspendInstitution(id, 'Suspended pending compliance review'),
    onSuccess: (inst) => {
      setFeedback(`Suspended institution: ${inst.name}`);
      void qc.invalidateQueries({ queryKey: ['admin-institutions'] });
      void qc.invalidateQueries({ queryKey: ['admin-analytics'] });
    },
  });

  const kpis = analyticsQuery.data?.kpis;

  return (
    <AppShell
      title="Platform Administration & Analytics"
      subtitle="Network integrity, institutional licence verification, operational metrics, and immutable audit trail."
      actions={
        <Badge tone="teal">
          <Radio className="h-3.5 w-3.5" /> {eventsQuery.data?.queuedJobsCount || 0} SQS jobs ·{' '}
          {eventsQuery.data?.sentEmailsCount || 0} SES emails
        </Badge>
      }
    >
      {feedback && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-3 text-xs flex items-center justify-between">
          <span>{feedback}</span>
          <button onClick={() => setFeedback(null)} className="underline">Dismiss</button>
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        <MetricTile label="Active Verified" value={kpis?.activeVerifiedRequests ?? '—'} subtext={`${kpis?.awaitingVerification ?? 0} awaiting review`} icon={<Activity className="h-4 w-4" />} accent="teal" />
        <MetricTile label="Fulfilment Rate" value={`${kpis?.fulfilmentRatePct ?? 0}%`} subtext={`${kpis?.fulfilledRequests ?? 0}/${kpis?.totalRequests ?? 0} requests`} icon={<CheckCircle2 className="h-4 w-4" />} accent="green" />
        <MetricTile label="Available Donors" value={kpis?.availableDonors ?? '—'} subtext={`of ${kpis?.totalDonors ?? 0} opted-in`} icon={<Users className="h-4 w-4" />} accent="teal" />
        <MetricTile label="Donor Response" value={`${kpis?.donorResponseRatePct ?? 0}%`} subtext={`${kpis?.totalMatchesGenerated ?? 0} total matches`} icon={<Building2 className="h-4 w-4" />} accent="slate" />
        <MetricTile label="Flagged Cases" value={kpis?.flaggedRequests ?? 0} subtext={`${kpis?.pendingInstitutions ?? 0} pending banks`} icon={<AlertTriangle className="h-4 w-4" />} accent="amber" />
      </div>

      {/* Charts */}
      <div className="grid lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Requests by Blood Component</CardTitle>
            <span className="text-xs text-slate-500">Operational distribution</span>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analyticsQuery.data?.requestsByComponent || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8ed" />
                <XAxis dataKey="component" tick={{ fontSize: 11, fill: '#64748b' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip />
                <Bar dataKey="count" fill="#1f7a7e" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Available Donors by Blood Group</CardTitle>
            <span className="text-xs text-slate-500">Self-reported & opted-in</span>
          </CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analyticsQuery.data?.availableDonorsByBloodGroup || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8ed" />
                <XAxis dataKey="bloodGroup" tick={{ fontSize: 11, fill: '#64748b' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip />
                <Bar dataKey="count" fill="#0d9488" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Institutional Verification Table */}
      <Card>
        <CardHeader>
          <CardTitle>Institutional Licence Governance</CardTitle>
          <Badge tone="neutral">{(institutionsQuery.data || []).length} registered</Badge>
        </CardHeader>
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-500 border-b border-clinical-border">
              <tr>
                <th className="text-left px-4 py-2.5 font-medium">Institution</th>
                <th className="text-left px-4 py-2.5 font-medium">Licence Reference</th>
                <th className="text-left px-4 py-2.5 font-medium">City</th>
                <th className="text-left px-4 py-2.5 font-medium">Status</th>
                <th className="text-right px-4 py-2.5 font-medium">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(institutionsQuery.data || []).map((inst) => (
                <tr key={inst.institutionId}>
                  <td className="px-4 py-3 font-medium text-slate-900">{inst.name}</td>
                  <td className="px-4 py-3 font-mono text-slate-600">{inst.licenceReference}</td>
                  <td className="px-4 py-3 text-slate-600">{inst.city}</td>
                  <td className="px-4 py-3">
                    <Badge
                      tone={
                        inst.verificationStatus === 'APPROVED'
                          ? 'green'
                          : inst.verificationStatus === 'PENDING'
                            ? 'amber'
                            : 'red'
                      }
                    >
                      {inst.verificationStatus}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 text-right space-x-2">
                    {inst.verificationStatus !== 'APPROVED' && (
                      <Button size="sm" onClick={() => approveMutation.mutate(inst.institutionId)}>
                        Approve
                      </Button>
                    )}
                    {inst.verificationStatus === 'APPROVED' && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => suspendMutation.mutate(inst.institutionId)}
                      >
                        Suspend
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Regional Map */}
      {geoQuery.data && (
        <Card>
          <CardHeader>
            <CardTitle>Geographic Demand & Supply Distribution</CardTitle>
            <span className="text-xs text-slate-500">Gorakhpur synthetic network</span>
          </CardHeader>
          <CardContent>
            <GeospatialMap data={geoQuery.data} height={320} />
          </CardContent>
        </Card>
      )}

      {/* Immutable Audit Trail */}
      <Card>
        <CardHeader>
          <CardTitle>Immutable Audit Trail</CardTitle>
          <ShieldAlert className="h-4 w-4 text-slate-500" />
        </CardHeader>
        <div className="overflow-x-auto max-h-80">
          <table className="w-full text-xs">
            <thead className="bg-slate-50 text-slate-500 border-b border-clinical-border sticky top-0">
              <tr>
                <th className="text-left px-4 py-2 font-medium">Action</th>
                <th className="text-left px-4 py-2 font-medium">Actor</th>
                <th className="text-left px-4 py-2 font-medium">Resource</th>
                <th className="text-left px-4 py-2 font-medium">Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(auditQuery.data || []).map((evt) => (
                <tr key={evt.eventId}>
                  <td className="px-4 py-2.5 font-mono font-medium text-slate-900">{evt.action}</td>
                  <td className="px-4 py-2.5 text-slate-600">{evt.actorId} ({evt.actorRole})</td>
                  <td className="px-4 py-2.5 font-mono text-slate-500">{evt.resourceType}#{evt.resourceId}</td>
                  <td className="px-4 py-2.5 text-slate-500">{formatRelativeTime(evt.timestamp)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </AppShell>
  );
};
