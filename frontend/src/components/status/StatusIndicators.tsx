import React from 'react';
import { AlertCircle, CheckCircle2, Clock, Info, ShieldCheck } from 'lucide-react';
import { Badge } from '@/components/ui/primitives';
import { STATUS_LABELS, cn } from '@/lib/utils';
import type { FreshnessMeta, RequestStatus, RequestUrgency } from '@/types/domain';

export const MedicalDisclaimerBanner: React.FC<{ compact?: boolean }> = ({ compact }) => (
  <div
    className={cn(
      'rounded-xl border border-brand-200 bg-brand-50/70 text-brand-900 flex items-start gap-2.5',
      compact ? 'px-3 py-2 text-xs' : 'px-4 py-3 text-xs leading-relaxed'
    )}
  >
    <ShieldCheck className="h-4 w-4 text-brand-600 shrink-0 mt-0.5" />
    <p>
      <span className="font-semibold">Clinical safety boundary:</span> BloodBridge supports
      preliminary discovery and coordination only. It does <span className="font-medium">not</span>{' '}
      certify medical eligibility, transfusion compatibility, or guaranteed stock. Final testing
      and clinical decisions belong strictly to licensed blood banks and authorised physicians.
    </p>
  </div>
);

export const RequestStatusBadge: React.FC<{ status: RequestStatus }> = ({ status }) => {
  const toneMap: Record<RequestStatus, 'amber' | 'blue' | 'teal' | 'green' | 'neutral' | 'red'> = {
    PENDING_VERIFICATION: 'amber',
    UNDER_VERIFICATION: 'amber',
    VERIFIED: 'blue',
    MATCHING: 'teal',
    RESPONSES_RECEIVED: 'teal',
    COORDINATION_IN_PROGRESS: 'blue',
    PARTIALLY_FULFILLED: 'amber',
    FULFILLED: 'green',
    CANCELLED: 'neutral',
    EXPIRED: 'red',
  };
  return <Badge tone={toneMap[status]}>{STATUS_LABELS[status] || status}</Badge>;
};

export const UrgencyBadge: React.FC<{ urgency: RequestUrgency }> = ({ urgency }) => {
  if (urgency === 'critical') return <Badge tone="red">Critical</Badge>;
  if (urgency === 'urgent') return <Badge tone="amber">Urgent</Badge>;
  return <Badge tone="neutral">Standard</Badge>;
};

export const FreshnessBadge: React.FC<{ freshness?: FreshnessMeta }> = ({ freshness }) => {
  if (!freshness || freshness.status === 'unknown') {
    return <Badge tone="neutral">Unknown age</Badge>;
  }
  const ageText = freshness.ageHours !== null ? `${freshness.ageHours}h old` : '';
  if (freshness.status === 'fresh') {
    return (
      <Badge tone="green">
        <CheckCircle2 className="h-3 w-3" /> Fresh · {ageText}
      </Badge>
    );
  }
  if (freshness.status === 'aging') {
    return (
      <Badge tone="amber">
        <Clock className="h-3 w-3" /> Aging · {ageText}
      </Badge>
    );
  }
  return (
    <Badge tone="red">
      <AlertCircle className="h-3 w-3" /> Stale · {ageText}
    </Badge>
  );
};

export const BloodGroupChip: React.FC<{ group: string; component?: string }> = ({
  group,
  component,
}) => (
  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-900 text-white text-xs font-semibold font-mono tracking-tight">
    <span>{group}</span>
    {component && <span className="text-slate-300 font-sans font-normal">· {component}</span>}
  </span>
);

const LIFECYCLE_STEPS: Array<{ key: RequestStatus; label: string }> = [
  { key: 'PENDING_VERIFICATION', label: 'Created' },
  { key: 'UNDER_VERIFICATION', label: 'Review' },
  { key: 'VERIFIED', label: 'Verified' },
  { key: 'MATCHING', label: 'Matching' },
  { key: 'RESPONSES_RECEIVED', label: 'Responses' },
  { key: 'FULFILLED', label: 'Fulfilled' },
];

export const RequestLifecycleTimeline: React.FC<{ status: RequestStatus }> = ({ status }) => {
  const rankMap: Record<RequestStatus, number> = {
    PENDING_VERIFICATION: 0,
    UNDER_VERIFICATION: 1,
    VERIFIED: 2,
    MATCHING: 3,
    RESPONSES_RECEIVED: 4,
    COORDINATION_IN_PROGRESS: 4,
    PARTIALLY_FULFILLED: 4,
    FULFILLED: 5,
    CANCELLED: -1,
    EXPIRED: -1,
  };
  const activeRank = rankMap[status];

  if (activeRank === -1) {
    return (
      <div className="flex items-center gap-2 text-xs text-slate-500 bg-slate-50 rounded-lg px-3 py-2 border border-slate-200">
        <Info className="h-3.5 w-3.5" />
        Lifecycle closed with status <span className="font-semibold text-slate-700">{STATUS_LABELS[status]}</span>.
      </div>
    );
  }

  return (
    <div className="flex items-center gap-1 w-full overflow-x-auto py-1">
      {LIFECYCLE_STEPS.map((step, idx) => {
        const done = idx < activeRank || status === 'FULFILLED';
        const current = idx === activeRank && status !== 'FULFILLED';
        return (
          <React.Fragment key={step.key}>
            <div className="flex flex-col items-center shrink-0 min-w-[68px]">
              <div
                className={cn(
                  'h-2.5 w-2.5 rounded-full border-2 transition-colors',
                  done
                    ? 'bg-emerald-500 border-emerald-500'
                    : current
                      ? 'bg-brand-600 border-brand-600 ring-4 ring-brand-100'
                      : 'bg-white border-slate-300'
                )}
              />
              <span
                className={cn(
                  'text-[10px] mt-1.5 font-medium whitespace-nowrap',
                  done ? 'text-emerald-700' : current ? 'text-brand-700' : 'text-slate-400'
                )}
              >
                {step.label}
              </span>
            </div>
            {idx < LIFECYCLE_STEPS.length - 1 && (
              <div
                className={cn(
                  'h-0.5 flex-1 min-w-[14px] -mt-4',
                  idx < activeRank ? 'bg-emerald-400' : 'bg-slate-200'
                )}
              />
            )}
          </React.Fragment>
        );
      })}
    </div>
  );
};
