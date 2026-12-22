import React, { useMemo, useState } from 'react';
import { Building2, Clock, MapPin, Shield, Users } from 'lucide-react';
import type { GeoOverview } from '@/types/domain';
import { Badge } from '@/components/ui/primitives';
import { FreshnessBadge } from '@/components/status/StatusIndicators';

interface GeospatialMapProps {
  data: GeoOverview;
  onSelectInstitution?: (institutionId: string) => void;
  height?: number;
}

/**
 * Privacy-preserving regional geospatial map.
 * Visually distinguishes verified licensed blood banks from aggregated (~5 km) geohash donor clusters.
 * Structured to swap in Amazon Location Service vector tiles in production deployment.
 */
export const GeospatialMap: React.FC<GeospatialMapProps> = ({
  data,
  onSelectInstitution,
  height = 360,
}) => {
  const [selectedId, setSelectedId] = useState<string | null>(
    data.institutions[0]?.institutionId || null
  );
  const [hoveredCluster, setHoveredCluster] = useState<string | null>(null);

  const bounds = useMemo(() => {
    const lats = [
      data.origin.lat,
      ...data.institutions.map((i) => i.lat),
      ...data.donorClusters.map((c) => c.centerLat),
    ];
    const lons = [
      data.origin.lon,
      ...data.institutions.map((i) => i.lon),
      ...data.donorClusters.map((c) => c.centerLon),
    ];
    const padLat = 0.025;
    const padLon = 0.03;
    return {
      minLat: Math.min(...lats) - padLat,
      maxLat: Math.max(...lats) + padLat,
      minLon: Math.min(...lons) - padLon,
      maxLon: Math.max(...lons) + padLon,
    };
  }, [data]);

  const width = 680;
  const project = (lat: number, lon: number) => {
    const x = ((lon - bounds.minLon) / Math.max(bounds.maxLon - bounds.minLon, 0.01)) * width;
    const y = (1 - (lat - bounds.minLat) / Math.max(bounds.maxLat - bounds.minLat, 0.01)) * height;
    return { x, y };
  };

  const originPt = project(data.origin.lat, data.origin.lon);
  const selectedInst = data.institutions.find((i) => i.institutionId === selectedId);
  const activeCluster = data.donorClusters.find((c) => c.locationCell === hoveredCluster);

  return (
    <div className="space-y-3">
      <div className="relative rounded-2xl border border-clinical-border overflow-hidden bg-[#f1f6f7]">
        {/* Map grid + legend bar */}
        <div className="absolute top-3 left-3 z-10 flex flex-wrap items-center gap-2">
          <div className="bg-white/95 backdrop-blur border border-slate-200 rounded-lg px-2.5 py-1.5 text-[11px] font-medium text-slate-700 flex items-center gap-1.5 shadow-sm">
            <span className="h-2.5 w-2.5 rounded-sm bg-brand-600 inline-block" />
            Verified Blood Banks ({data.institutions.length})
          </div>
          <div className="bg-white/95 backdrop-blur border border-slate-200 rounded-lg px-2.5 py-1.5 text-[11px] font-medium text-slate-700 flex items-center gap-1.5 shadow-sm">
            <span className="h-2.5 w-2.5 rounded-full bg-emerald-500/70 inline-block" />
            Anonymised Donor Cells ({data.donorClusters.length})
          </div>
        </div>

        <div className="absolute top-3 right-3 z-10 bg-white/90 backdrop-blur border border-slate-200 rounded-lg px-2.5 py-1 text-[10px] text-slate-500 font-mono">
          Radius: {data.radiusKm} km · Geohash p=5
        </div>

        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="w-full h-auto block select-none"
          role="img"
          aria-label="Geospatial coordination map of verified blood banks and donor clusters"
        >
          <defs>
            <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
              <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#dbe7e8" strokeWidth="0.8" />
            </pattern>
            <radialGradient id="searchRing" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#1f7a7e" stopOpacity="0.10" />
              <stop offset="100%" stopColor="#1f7a7e" stopOpacity="0.02" />
            </radialGradient>
          </defs>

          <rect width={width} height={height} fill="url(#grid)" />

          {/* Subtle illustrative road corridors */}
          <path
            d={`M 0 ${height * 0.62} Q ${width * 0.35} ${height * 0.52}, ${width} ${height * 0.34}`}
            fill="none"
            stroke="#d4e2e3"
            strokeWidth="3"
          />
          <path
            d={`M ${width * 0.44} 0 Q ${width * 0.48} ${height * 0.5}, ${width * 0.55} ${height}`}
            fill="none"
            stroke="#d4e2e3"
            strokeWidth="2.5"
          />

          {/* Search radius aura */}
          <circle
            cx={originPt.x}
            cy={originPt.y}
            r={Math.min(width, height) * 0.38}
            fill="url(#searchRing)"
            stroke="#1f7a7e"
            strokeOpacity="0.3"
            strokeDasharray="6 6"
          />

          {/* Layer 1: Privacy-coarsened donor cluster bubbles */}
          {data.donorClusters.map((cluster) => {
            const pt = project(cluster.centerLat, cluster.centerLon);
            const r = Math.min(28, 13 + cluster.availableDonorCount * 4);
            const isHovered = hoveredCluster === cluster.locationCell;
            return (
              <g
                key={cluster.locationCell}
                className="cursor-pointer"
                onMouseEnter={() => setHoveredCluster(cluster.locationCell)}
                onMouseLeave={() => setHoveredCluster(null)}
              >
                <circle
                  cx={pt.x}
                  cy={pt.y}
                  r={r + (isHovered ? 4 : 0)}
                  fill="#10b981"
                  fillOpacity={isHovered ? 0.28 : 0.16}
                  stroke="#059669"
                  strokeOpacity={0.55}
                  strokeWidth={isHovered ? 2 : 1.2}
                />
                <text
                  x={pt.x}
                  y={pt.y + 4}
                  textAnchor="middle"
                  fontSize="11"
                  fontWeight="600"
                  fill="#065f46"
                >
                  {cluster.availableDonorCount}
                </text>
              </g>
            );
          })}

          {/* Layer 2: Verified licensed institutions */}
          {data.institutions.map((inst) => {
            const pt = project(inst.lat, inst.lon);
            const isSelected = inst.institutionId === selectedId;
            return (
              <g
                key={inst.institutionId}
                className="cursor-pointer"
                onClick={() => {
                  setSelectedId(inst.institutionId);
                  onSelectInstitution?.(inst.institutionId);
                }}
              >
                {isSelected && (
                  <circle cx={pt.x} cy={pt.y} r="19" fill="#166064" fillOpacity="0.16" />
                )}
                <rect
                  x={pt.x - 10}
                  y={pt.y - 10}
                  width="20"
                  height="20"
                  rx="6"
                  fill={isSelected ? '#0d3133' : '#166064'}
                  stroke="#ffffff"
                  strokeWidth="2"
                />
                <path
                  d={`M ${pt.x} ${pt.y - 4.5} v 9 M ${pt.x - 4.5} ${pt.y} h 9`}
                  stroke="#ffffff"
                  strokeWidth="2"
                  strokeLinecap="round"
                />
                <text
                  x={pt.x}
                  y={pt.y + 23}
                  textAnchor="middle"
                  fontSize="10"
                  fontWeight="600"
                  fill="#0f172a"
                >
                  {inst.name.split(',')[0].slice(0, 22)}
                </text>
              </g>
            );
          })}
        </svg>

        {/* Bottom inspector overlay */}
        <div className="bg-white border-t border-clinical-border px-4 py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
          {activeCluster ? (
            <div className="flex flex-wrap items-center gap-2 text-slate-700">
              <Users className="h-4 w-4 text-emerald-600" />
              <span className="font-semibold">Cell {activeCluster.locationCell}</span>
              <span>· {activeCluster.availableDonorCount} opted-in available donor(s)</span>
              <span className="text-slate-400">
                (Groups:{' '}
                {Object.entries(activeCluster.bloodGroups)
                  .map(([g, c]) => `${g}: ${c}`)
                  .join(', ')}
                )
              </span>
            </div>
          ) : selectedInst ? (
            <div className="flex flex-wrap items-center gap-3 text-slate-700">
              <Building2 className="h-4 w-4 text-brand-600 shrink-0" />
              <span className="font-semibold text-slate-900">{selectedInst.name}</span>
              <span className="inline-flex items-center gap-1 text-slate-500">
                <MapPin className="h-3 w-3" /> {selectedInst.distanceKm} km (~{selectedInst.estimatedTravelMinutes} min)
              </span>
              <Badge tone="teal">{selectedInst.totalUnits} total units</Badge>
              <FreshnessBadge freshness={selectedInst.freshness} />
              <span className="inline-flex items-center gap-1 text-slate-500">
                <Clock className="h-3 w-3" /> {selectedInst.hours}
              </span>
            </div>
          ) : (
            <span className="text-slate-500">Click a blood bank or hover a green cluster cell for details.</span>
          )}
          <span className="inline-flex items-center gap-1 text-[11px] text-slate-500 shrink-0">
            <Shield className="h-3 w-3 text-brand-600" /> Exact donor coordinates hidden
          </span>
        </div>
      </div>
      <p className="text-[11px] text-slate-500">{data.privacyNotice}</p>
    </div>
  );
};
