import { type Asset, chartSeries, lastObservation } from '../../api'
import { assetName } from '../../navigation'
import { type StationPin, stationState, toneColor } from './scene'

/** A plant's transformers in its scene: grey until their twins' verdicts are read. */
export function unreadStations(stations: Asset[], block?: (asset: Asset) => number | undefined): StationPin[] {
  return stations.map(asset => ({ id: asset.id, name: assetName(asset), tone: 'none', label: 'Karar yok', color: toneColor.none, block: block?.(asset) }))
}

/** Each transformer's latest verdict and frozen-sensor flag at `at` (ms), as its pin in the plant's scene. */
export function readStations(stations: Asset[], at: number, signal: AbortSignal, block?: (asset: Asset) => number | undefined) {
  return Promise.all(stations.map(async (asset): Promise<StationPin> => {
    const read = (name: string) => lastObservation(chartSeries, { site_id: asset.site_id, equipment_id: asset.id, signal: name }, at, 4, signal)
      .then(s => s?.quality?.toLowerCase() === 'good' ? s.normalized_value : null, () => null)
    const [change, stuck] = await Promise.all([read('change_verdict'), read('oil_sensor_stuck')])
    const state = stationState(change, stuck)
    return { id: asset.id, name: assetName(asset), ...state, color: toneColor[state.tone], block: block?.(asset) }
  }))
}
