/** Guided example targets. Notes describe known scientific caveats. */
export interface Example {
  name: string
  label: string
  radiusArcmin: number
  limit: number
  note: string
}

export const EXAMPLES: Example[] = [
  {
    name: 'Pleiades',
    label: 'Pleiades (M45)',
    radiusArcmin: 6,
    limit: 2000,
    note: 'Open cluster at ~136 pc. Nearby Gaia sources are not necessarily cluster members.',
  },
  {
    name: 'M31',
    label: 'Andromeda (M31)',
    radiusArcmin: 3,
    limit: 2000,
    note: 'Most Gaia sources here are Milky Way foreground stars; M31 itself is unresolved by Gaia.',
  },
  {
    name: 'M42',
    label: 'Orion Nebula (M42)',
    radiusArcmin: 4,
    limit: 2000,
    note: 'Nebulosity and crowding affect Gaia photometry; check RUWE and missing BP/RP.',
  },
  {
    name: 'Hyades',
    label: 'Hyades',
    radiusArcmin: 10,
    limit: 2000,
    note: 'The Hyades span >10 deg on the sky, so a small cone samples only a fraction of the cluster.',
  },
  {
    name: 'Vega',
    label: 'Vega',
    radiusArcmin: 2,
    limit: 500,
    note: 'Gaia DR3 is incomplete for very bright stars (G < ~3); Vega itself may be absent.',
  },
  {
    name: 'Sirius',
    label: 'Sirius',
    radiusArcmin: 2,
    limit: 500,
    note: 'Sirius (G ~ -1.5) saturates Gaia; expect it to be missing and nearby sources affected.',
  },
]
