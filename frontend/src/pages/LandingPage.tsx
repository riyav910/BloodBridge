import React from 'react';
import { Link } from 'react-router-dom';
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  CloudCog,
  Compass,
  Droplets,
  Lock,
  Radio,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { Button, Card, Badge } from '@/components/ui/primitives';
import { MedicalDisclaimerBanner } from '@/components/status/StatusIndicators';

export const LandingPage: React.FC = () => {
  return (
    <div className="min-h-screen bg-clinical-surface text-slate-900">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 bg-white/90 backdrop-blur border-b border-clinical-border">
        <div className="max-w-7xl mx-auto px-5 sm:px-8 h-16 flex items-center justify-between">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-brand-600 text-white flex items-center justify-center shadow-soft">
              <Droplets className="h-5 w-5" />
            </div>
            <div>
              <span className="font-bold text-slate-900 tracking-tight">BloodBridge</span>
              <span className="hidden sm:inline text-xs text-slate-500 ml-2">
                Emergency Blood Coordination
              </span>
            </div>
          </Link>
          <div className="flex items-center gap-2.5">
            <Link to="/login">
              <Button variant="ghost" size="sm">
                Sign In
              </Button>
            </Link>
            <Link to="/register">
              <Button size="sm">
                Join Network <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            </Link>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="max-w-7xl mx-auto px-5 sm:px-8 pt-14 pb-12 lg:pt-20 lg:pb-16">
        <div className="grid lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-7 space-y-6">
            <Badge tone="teal">AWS Serverless · Event-Driven Coordination Network</Badge>
            <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-slate-900 leading-[1.12]">
              Coordinate emergency blood requests without chaos or broadcast spam.
            </h1>
            <p className="text-base sm:text-lg text-slate-600 leading-relaxed max-w-2xl">
              BloodBridge connects verified patient requirements with licensed blood banks and
              consent-based voluntary donors using component-specific screening rules, geohash
              proximity matching, and auditable event-driven workflows.
            </p>
            <div className="flex flex-wrap gap-3 pt-1">
              <Link to="/login">
                <Button size="lg">
                  Launch Interactive Demo <ArrowRight className="h-4 w-4" />
                </Button>
              </Link>
              <Link to="/register">
                <Button variant="outline" size="lg">
                  Register as Donor or Hospital
                </Button>
              </Link>
            </div>
            <div className="pt-2 max-w-2xl">
              <MedicalDisclaimerBanner compact />
            </div>
          </div>

          {/* Illustrative Request Card Preview */}
          <div className="lg:col-span-5">
            <Card className="p-6 shadow-card border-slate-200/90 space-y-4">
              <div className="flex items-center justify-between">
                <Badge tone="neutral">Illustrative Example</Badge>
                <Badge tone="red">Critical · Verified</Badge>
              </div>
              <div className="grid grid-cols-2 gap-3 bg-slate-50 rounded-xl p-4 border border-slate-200/70">
                <div>
                  <div className="text-[11px] uppercase tracking-wider text-slate-500">Blood Group</div>
                  <div className="text-xl font-bold text-slate-900 font-mono mt-0.5">O Negative</div>
                </div>
                <div>
                  <div className="text-[11px] uppercase tracking-wider text-slate-500">Component</div>
                  <div className="text-lg font-semibold text-slate-900 mt-0.5">Red Blood Cells</div>
                </div>
                <div>
                  <div className="text-[11px] uppercase tracking-wider text-slate-500">Quantity</div>
                  <div className="text-sm font-medium text-slate-800 mt-0.5">2 Units</div>
                </div>
                <div>
                  <div className="text-[11px] uppercase tracking-wider text-slate-500">Required By</div>
                  <div className="text-sm font-medium text-slate-800 mt-0.5">Within 6 hours</div>
                </div>
              </div>
              <div className="space-y-2 text-sm">
                <div className="flex items-center justify-between text-slate-700">
                  <span className="inline-flex items-center gap-1.5">
                    <Building2 className="h-4 w-4 text-brand-600" />
                    District Hospital, Gorakhpur
                  </span>
                  <span className="text-xs font-mono text-emerald-700 font-medium">Verified</span>
                </div>
                <div className="h-px bg-slate-100" />
                <div className="flex items-center justify-between text-xs text-slate-600">
                  <span>Preliminary candidates ranked</span>
                  <span className="font-semibold text-slate-900">4 nearby (O-, opted-in)</span>
                </div>
                <div className="flex items-center justify-between text-xs text-slate-600">
                  <span>Targeted batch notified</span>
                  <span className="font-semibold text-brand-700">3 notified · 1 accepted</span>
                </div>
                <div className="flex items-center justify-between text-xs text-slate-600">
                  <span>Donor PII shared with requester</span>
                  <span className="font-semibold text-emerald-700">None (alias only)</span>
                </div>
              </div>
            </Card>
          </div>
        </div>
      </section>

      {/* Three Engineering Pillars */}
      <section className="bg-white border-y border-clinical-border py-14">
        <div className="max-w-7xl mx-auto px-5 sm:px-8 space-y-8">
          <div className="max-w-2xl">
            <h2 className="text-2xl font-bold tracking-tight text-slate-900">
              Built as a cloud-native coordination engine, not a donor directory
            </h2>
            <p className="text-sm text-slate-600 mt-2">
              Three core engineering pillars separate BloodBridge from static blood-group spreadsheets.
            </p>
          </div>
          <div className="grid md:grid-cols-3 gap-6">
            <Card className="p-6 space-y-3">
              <div className="h-10 w-10 rounded-xl bg-brand-50 text-brand-600 flex items-center justify-center">
                <Compass className="h-5 w-5" />
              </div>
              <h3 className="text-base font-semibold text-slate-900">Intelligent Geospatial Matching</h3>
              <p className="text-sm text-slate-600 leading-relaxed">
                Two-stage filtering with component-specific RBC, platelet, and plasma preliminary rules,
                geohash cell discovery, freshness weighting, and controlled batch outreach.
              </p>
            </Card>
            <Card className="p-6 space-y-3">
              <div className="h-10 w-10 rounded-xl bg-emerald-50 text-emerald-700 flex items-center justify-center">
                <Radio className="h-5 w-5" />
              </div>
              <h3 className="text-base font-semibold text-slate-900">Event-Driven Coordination</h3>
              <p className="text-sm text-slate-600 leading-relaxed">
                Institutional verification emits EventBridge domain events into SQS/SNS/SES workers
                with idempotent delivery, DLQ retries, and automatic withdrawal on fulfilment.
              </p>
            </Card>
            <Card className="p-6 space-y-3">
              <div className="h-10 w-10 rounded-xl bg-slate-100 text-slate-800 flex items-center justify-center">
                <CloudCog className="h-5 w-5" />
              </div>
              <h3 className="text-base font-semibold text-slate-900">Secure Serverless AWS Core</h3>
              <p className="text-sm text-slate-600 leading-relaxed">
                Single-table DynamoDB with 5 GSIs, conditional reservation locks preventing double
                booking, Cognito RBAC across 5 roles, KMS-encrypted storage, and immutable audit trails.
              </p>
            </Card>
          </div>
        </div>
      </section>

      {/* Five Distinct Roles */}
      <section className="max-w-7xl mx-auto px-5 sm:px-8 py-14 space-y-8">
        <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
          <div>
            <h2 className="text-2xl font-bold tracking-tight text-slate-900">Five distinct user roles</h2>
            <p className="text-sm text-slate-600 mt-1">
              Clear separation between clinical verification, institutional operations, and platform administration.
            </p>
          </div>
          <Link to="/login">
            <Button variant="secondary" size="sm">Explore all 5 demo portals</Button>
          </Link>
        </div>

        <div className="grid sm:grid-cols-2 lg:grid-cols-5 gap-4">
          {[
            { title: 'Requester', desc: 'Submit structured requirements, track status & institution responses.' },
            { title: 'Donor', desc: 'Manage opt-in consent, radius, availability toggle & targeted alerts.' },
            { title: 'Blood Bank / Hospital', desc: 'Publish freshness-tracked stock and respond to verified requests.' },
            { title: 'Medical Verifier', desc: 'Validate clinical details & trigger matching workflows securely.' },
            { title: 'Platform Admin', desc: 'Verify institutional licences, monitor flags, analytics & audit logs.' },
          ].map((role) => (
            <Card key={role.title} className="p-4 space-y-2">
              <div className="flex items-center gap-1.5 text-brand-700 font-semibold text-sm">
                <CheckCircle2 className="h-4 w-4 shrink-0" />
                {role.title}
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">{role.desc}</p>
            </Card>
          ))}
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-clinical-border bg-white py-8">
        <div className="max-w-7xl mx-auto px-5 sm:px-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 text-xs text-slate-500">
          <div className="flex items-center gap-2">
            <Lock className="h-3.5 w-3.5 text-brand-600" />
            Designed as an additional coordination layer alongside licensed blood banks & official registries.
          </div>
          <div className="flex items-center gap-4">
            <span className="inline-flex items-center gap-1">
              <ShieldCheck className="h-3.5 w-3.5" /> DPDP-minded consent controls
            </span>
            <span className="inline-flex items-center gap-1">
              <Users className="h-3.5 w-3.5" /> Synthetic data demo
            </span>
          </div>
        </div>
      </footer>
    </div>
  );
};
