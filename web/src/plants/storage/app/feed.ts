// Readings a host screen gives the twin in place of its scenario sliders. Power is in MW, positive discharge; a
// missing reading leaves the slider where it is. `basis` says whether the host monitors the plant or simulates it.
export type TwinFeed = {
  basis: 'monitor' | 'simulate'
  powerMW: number | null
  soc: number | null
  rackTemp: number | null
}

/** The slider values a feed sets: power as a share of the plant's rating, charge and rack temperature. */
export function fedSliders(feed: TwinFeed, plantMW: number) {
  const share = feed.powerMW === null || !plantMW ? null : Math.max(-1, Math.min(1, feed.powerMW / plantMW))
  return { power: share, soc: feed.soc, rack: feed.rackTemp }
}
