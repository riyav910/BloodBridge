import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Building2, CheckCircle2, Droplets, Package, Send } from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import {
  BloodGroupChip,
  FreshnessBadge,
  MedicalDisclaimerBanner,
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
} from '@/components/ui/primitives';
import { institutionsApi, requestsApi } from '@/services/api';
import { useAuthStore } from '@/store/authStore';
import { BLOOD_GROUPS, COMPONENT_TYPES, formatRelativeTime } from '@/lib/utils';
import type { BloodGroup, ComponentType } from '@/types/domain';

export const InstitutionDashboard: React.FC = () => {
  const qc = useQueryClient();
  const user = useAuthStore((s) => s.user);
  const instId = user?.institutionId || 'inst_gkp_01';

  const [bg, setBg] = useState<BloodGroup>('O-');
  const [comp, setComp] = useState<ComponentType>('RBC');
  const [units, setUnits] = useState(4);
  const [feedback, setFeedback] = useState<string | null>(null);

  const instQuery = useQuery({
    queryKey: ['institution', instId],
    queryFn: () => institutionsApi.get(instId),
  });
  const reqsQuery = useQuery({
    queryKey: ['institution-requests'],
    queryFn: () => requestsApi.list(),
  });

  const stockMutation = useMutation({
    mutationFn: institutionsApi.upsertInventory,
    onSuccess: (item) => {
      setFeedback(`Updated ${item.bloodGroup} ${item.component} stock to ${item.availableUnits} unit(s).`);
      void qc.invalidateQueries({ queryKey: ['institution', instId] });
    },
  });

  const respondMutation = useMutation({
    mutationFn: ({ requestId, availableUnits, canFulfill, note }: { requestId: string; availableUnits: number; canFulfill: boolean; note: string }) =>
      institutionsApi.respondToRequest(requestId, { availableUnits, canFulfill, note }),
    onSuccess: () => {
      setFeedback('Institutional response recorded and visible to requester.');
      void qc.invalidateQueries({ queryKey: ['institution-requests'] });
    },
  });

  const inventory = instQuery.data?.inventory || [];
  const totalUnits = inventory.reduce((sum, i) => sum + i.availableUnits, 0);
  const freshCount = inventory.filter((i) => i.freshness.status === 'fresh').length;
  const staleCount = inventory.filter((i) => i.freshness.status === 'stale').length;
  const openRequests = (reqsQuery.data || []).filter((r) => !['FULFILLED', 'CANCELLED', 'EXPIRED'].includes(r.status));

  return (
    <AppShell
      title="Blood Bank / Hospital Operations"
      subtitle={instQuery.data ? `${instQuery.data.name} · Licence ${instQuery.data.licenceReference}` : 'Institutional inventory & request coordination'}
      actions={<Badge tone="green"><CheckCircle2 className="h-3.5 w-3.5" /> {instQuery.data?.verificationStatus || 'VERIFIED'}</Badge>}
    >
      <MedicalDisclaimerBanner compact />

      {feedback && (
        <div className="rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 px-4 py-3 text-xs flex items-center justify-between">
          <span>{feedback}</span>
          <button onClick={() => setFeedback(null)} className="underline">Dismiss</button>
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricTile label="Total Stock Units" value={totalUnits} icon={<Droplets className="h-4 w-4" />} accent="teal" />
        <MetricTile label="Fresh Entries (≤6h)" value={freshCount} icon={<CheckCircle2 className="h-4 w-4" />} accent="green" />
        <MetricTile label="Stale Entries (>24h)" value={staleCount} icon={<Package className="h-4 w-4" />} accent="amber" />
        <MetricTile label="Open Requests" value={openRequests.length} icon={<Building2 className="h-4 w-4" />} accent="slate" />
      </div>

      <div className="grid lg:grid-cols-12 gap-6 items-start">
        {/* Inventory Management */}
        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle>Verified Component Inventory</CardTitle>
            <span className="text-xs text-slate-500">Freshness-aware stock ledger</span>
          </CardHeader>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead className="bg-slate-50 border-b border-clinical-border text-slate-500">
                <tr>
                  <th className="text-left px-4 py-2.5 font-medium">Component</th>
                  <th className="text-left px-4 py-2.5 font-medium">Available Units</th>
                  <th className="text-left px-4 py-2.5 font-medium">Freshness</th>
                  <th className="text-left px-4 py-2.5 font-medium">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {inventory.map((item) => (
                  <tr key={item.inventoryId} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <BloodGroupChip group={item.bloodGroup} component={item.component} />
                    </td>
                    <td className="px-4 py-3 font-semibold text-slate-900 tabular-nums">{item.availableUnits} units</td>
                    <td className="px-4 py-3"><FreshnessBadge freshness={item.freshness} /></td>
                    <td className="px-4 py-3 text-slate-500">{formatRelativeTime(item.updatedAt)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <CardContent className="bg-slate-50/70 border-t border-slate-100">
            <form
              className="flex flex-wrap items-end gap-3"
              onSubmit={(e) => {
                e.preventDefault();
                stockMutation.mutate({ institutionId: instId, bloodGroup: bg, component: comp, availableUnits: units });
              }}
            >
              <div className="w-28">
                <label className="block text-[11px] font-medium text-slate-600 mb-1">Blood Group</label>
                <Select value={bg} onChange={(e) => setBg(e.target.value as BloodGroup)}>
                  {BLOOD_GROUPS.map((g) => <option key={g} value={g}>{g}</option>)}
                </Select>
              </div>
              <div className="w-40">
                <label className="block text-[11px] font-medium text-slate-600 mb-1">Component</label>
                <Select value={comp} onChange={(e) => setComp(e.target.value as ComponentType)}>
                  {COMPONENT_TYPES.map((c) => <option key={c.value} value={c.value}>{c.value}</option>)}
                </Select>
              </div>
              <div className="w-24">
                <label className="block text-[11px] font-medium text-slate-600 mb-1">Units</label>
                <Input type="number" min={0} max={500} value={units} onChange={(e) => setUnits(Number(e.target.value))} />
              </div>
              <Button type="submit" size="sm" disabled={stockMutation.isPending}>
                Update Stock
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Incoming Requests Response Panel */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Incoming Coordination Requests</CardTitle>
            <Badge tone="teal">{openRequests.length} active</Badge>
          </CardHeader>
          <div className="divide-y divide-slate-100 max-h-[520px] overflow-y-auto">
            {openRequests.map((req) => (
              <div key={req.requestId} className="p-4 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <BloodGroupChip group={req.bloodGroup} component={req.component} />
                  <UrgencyBadge urgency={req.urgency} />
                </div>
                <div className="flex items-center justify-between text-xs">
                  <span className="font-mono text-slate-600">{req.requestId}</span>
                  <RequestStatusBadge status={req.status} />
                </div>
                <p className="text-xs text-slate-600">
                  {req.quantityUnits} unit(s) · {req.institutionName}
                </p>
                <div className="flex items-center gap-2 pt-1">
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() =>
                      respondMutation.mutate({
                        requestId: req.requestId,
                        availableUnits: req.quantityUnits,
                        canFulfill: true,
                        note: 'Verified stock available subject to cross-matching.',
                      })
                    }
                  >
                    <Send className="h-3.5 w-3.5" /> Confirm Stock Available
                  </Button>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </AppShell>
  );
};
