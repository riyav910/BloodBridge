export type UserRole = 'requester' | 'donor' | 'institution' | 'verifier' | 'admin';

export type BloodGroup = 'O-' | 'O+' | 'A-' | 'A+' | 'B-' | 'B+' | 'AB-' | 'AB+';

export type ComponentType = 'RBC' | 'PLATELETS' | 'PLASMA' | 'WHOLE_BLOOD';

export type RequestUrgency = 'critical' | 'urgent' | 'standard';

export type RequestStatus =
  | 'PENDING_VERIFICATION'
  | 'UNDER_VERIFICATION'
  | 'VERIFIED'
  | 'MATCHING'
  | 'RESPONSES_RECEIVED'
  | 'COORDINATION_IN_PROGRESS'
  | 'PARTIALLY_FULFILLED'
  | 'FULFILLED'
  | 'CANCELLED'
  | 'EXPIRED';

export interface UserProfile {
  userId: string;
  email: string;
  fullName: string;
  role: UserRole;
  status: string;
  city: string;
  district: string;
  institutionId?: string | null;
  createdAt?: string;
}

export interface AuthResponse {
  accessToken: string;
  tokenType: string;
  user: UserProfile;
}

export interface FreshnessMeta {
  ageHours: number | null;
  status: 'fresh' | 'aging' | 'stale' | 'unknown';
}

export interface InventoryItem {
  inventoryId: string;
  institutionId: string;
  bloodGroup: BloodGroup;
  component: ComponentType;
  availableUnits: number;
  updatedAt: string;
  freshness: FreshnessMeta;
}

export interface Institution {
  institutionId: string;
  name: string;
  type: string;
  licenceReference: string;
  verificationStatus: 'PENDING' | 'APPROVED' | 'REJECTED' | 'SUSPENDED';
  city: string;
  district: string;
  address: string;
  phone: string;
  lat: number;
  lon: number;
  locationCell?: string;
  hours?: string;
  distanceKm?: number;
  estimatedTravelMinutes?: number;
  inventory?: InventoryItem[];
  updatedAt?: string;
}

export interface InstitutionResponse {
  responseId: string;
  institutionId: string;
  institutionName: string;
  availableUnits: number;
  canFulfill: boolean;
  note: string;
  updatedAt: string;
}

export interface BloodRequest {
  requestId: string;
  requesterId: string;
  institutionId: string;
  institutionName: string;
  bloodGroup: BloodGroup;
  component: ComponentType;
  quantityUnits: number;
  urgency: RequestUrgency;
  requiredBy?: string;
  status: RequestStatus;
  clinicalNotes: string;
  city: string;
  lat?: number;
  lon?: number;
  searchRadiusKm: number;
  matchedCount: number;
  acceptedCount: number;
  verifiedBy?: string | null;
  verifiedAt?: string | null;
  fulfilledAt?: string | null;
  flagged: boolean;
  flagReason?: string | null;
  isDemoData: boolean;
  createdAt: string;
  updatedAt: string;
  institutionResponses?: InstitutionResponse[];
  disclaimer?: string;
}

export interface MatchCandidate {
  matchId: string;
  donorAlias: string;
  donorId?: string;
  donorBloodGroup: BloodGroup;
  distanceKm: number;
  score: number;
  scoreBreakdown: {
    preference: number;
    availability: number;
    distance: number;
    freshness: number;
  };
  matchStatus: string;
  updatedAt: string;
}

export interface RequestMatchesPayload {
  requestId: string;
  status: RequestStatus;
  searchRadiusKm: number;
  totalMatches: number;
  acceptedCount: number;
  notifiedCount: number;
  ruleMetadata: {
    rule_version: string;
    component: string;
    policy: string;
    disclaimer: string;
  };
  matches: MatchCandidate[];
  privacyNotice: string;
}

export interface DonorProfile {
  donorId: string;
  bloodGroup: BloodGroup;
  city: string;
  district: string;
  locationCell: string;
  notificationRadiusKm: number;
  availability: boolean;
  preferredChannels: string[];
  selfReportedLastDonation?: string | null;
  activeCoordinationRequestId?: string | null;
  totalParticipations: number;
  updatedAt: string;
  selfReportedNotice: string;
}

export interface DonorNotification {
  notificationId: string;
  requestId: string;
  matchId?: string;
  bloodGroup: BloodGroup;
  component: ComponentType;
  quantityUnits: number;
  institutionName: string;
  approxDistanceKm: number;
  urgency: RequestUrgency;
  channel: string;
  deliveryStatus: string;
  response?: 'accepted' | 'declined' | null;
  requiredBy?: string;
  createdAt: string;
}

export interface ConsentItem {
  consentId: string;
  purpose: 'emergency_notifications' | 'location_matching' | 'analytics_anonymised';
  granted: boolean;
  grantedAt?: string | null;
  revokedAt?: string | null;
}

export interface GeoOverview {
  origin: { lat: number; lon: number };
  radiusKm: number;
  provider: string;
  institutions: Array<{
    institutionId: string;
    name: string;
    type: string;
    lat: number;
    lon: number;
    distanceKm: number;
    estimatedTravelMinutes: number;
    totalUnits: number;
    freshness: FreshnessMeta;
    hours: string;
    verified: boolean;
  }>;
  donorClusters: Array<{
    locationCell: string;
    centerLat: number;
    centerLon: number;
    availableDonorCount: number;
    bloodGroups: Record<string, number>;
    approxDistanceKm: number;
  }>;
  privacyNotice: string;
}

export interface AnalyticsPayload {
  kpis: {
    totalRequests: number;
    activeVerifiedRequests: number;
    awaitingVerification: number;
    fulfilledRequests: number;
    fulfilmentRatePct: number;
    flaggedRequests: number;
    totalDonors: number;
    availableDonors: number;
    verifiedInstitutions: number;
    pendingInstitutions: number;
    totalMatchesGenerated: number;
    donorResponseRatePct: number;
    totalStockUnits: number;
  };
  requestsByStatus: Array<{ status: string; count: number }>;
  requestsByComponent: Array<{ component: string; count: number }>;
  requestsByBloodGroup: Array<{ bloodGroup: string; count: number }>;
  availableDonorsByBloodGroup: Array<{ bloodGroup: string; count: number }>;
  note: string;
}

export interface AuditEvent {
  eventId: string;
  actorId: string;
  actorRole: string;
  action: string;
  resourceType: string;
  resourceId: string;
  timestamp: string;
  metadata?: Record<string, unknown>;
}
