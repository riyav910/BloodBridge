import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatRelativeTime(isoString?: string | null): string {
  if (!isoString) return '—';
  const ts = new Date(isoString).getTime();
  if (Number.isNaN(ts)) return isoString;
  const diffMin = Math.round((Date.now() - ts) / 60000);
  if (diffMin < 1) return 'just now';
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHrs = Math.round(diffMin / 60);
  if (diffHrs < 24) return `${diffHrs}h ago`;
  const diffDays = Math.round(diffHrs / 24);
  return `${diffDays}d ago`;
}

export function formatDeadline(isoString?: string | null): string {
  if (!isoString) return 'Flexible';
  const ts = new Date(isoString).getTime();
  if (Number.isNaN(ts)) return isoString;
  const diffHrs = Math.round((ts - Date.now()) / 3600000);
  if (diffHrs < 0) return `${Math.abs(diffHrs)}h overdue`;
  if (diffHrs === 0) return 'Within 1 hour';
  if (diffHrs < 24) return `Within ${diffHrs}h`;
  return new Date(isoString).toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export const BLOOD_GROUPS = ['O-', 'O+', 'A-', 'A+', 'B-', 'B+', 'AB-', 'AB+'] as const;
export const COMPONENT_TYPES = [
  { value: 'RBC', label: 'Red Blood Cells (RBC)' },
  { value: 'PLATELETS', label: 'Platelets' },
  { value: 'PLASMA', label: 'Plasma (FFP)' },
  { value: 'WHOLE_BLOOD', label: 'Whole Blood' },
] as const;

export const ROLE_LABELS: Record<string, string> = {
  requester: 'Patient Attendant',
  donor: 'Voluntary Donor',
  institution: 'Blood Bank / Hospital',
  verifier: 'Medical Verifier',
  admin: 'Platform Administrator',
};

export const STATUS_LABELS: Record<string, string> = {
  PENDING_VERIFICATION: 'Awaiting Verification',
  UNDER_VERIFICATION: 'Under Review',
  VERIFIED: 'Verified',
  MATCHING: 'Matching Active',
  RESPONSES_RECEIVED: 'Responses Received',
  COORDINATION_IN_PROGRESS: 'Coordinating',
  PARTIALLY_FULFILLED: 'Partially Fulfilled',
  FULFILLED: 'Fulfilled',
  CANCELLED: 'Cancelled',
  EXPIRED: 'Expired',
};
