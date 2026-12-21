import type { Asset } from '../../api'

// Only open the reference twin for a generating asset present in the authorized catalogue.
export function isWindUnit(asset?: Asset, plant?: Asset) {
  if (!asset || asset.kind === 'site' || asset.kind === 'storage' || asset.kind === 'battery') return false
  const technology = asset.technology?.trim() || (asset.kind === 'wind_turbine' ? 'wind' : plant?.technology?.trim())
  return technology === 'wind' &&
    (['generator', 'generating_unit', 'unit', 'turbine', 'wind_turbine'].includes(asset.kind) || asset.attributes?.fleet_unit === true)
}
