import type { RuleId } from './layers/3-calc'

// The portal's anomaly case library for solar plants (server/yont_io/case_library/solar.json) names the same problems the
// twin's rules find. A finding shows the case it matches, so an operator meets one name for one problem. A rule with
// no case in the library gets none.
export const PV_CASE: Partial<Record<RuleId, string>> = {
  'string-fault': 'PV-01',
  'plant-wide-loss': 'PV-03',
  'inverter-offline': 'PV-04',
  'station-offline': 'PV-04',
  curtailment: 'PV-05',
  'unflagged-limit': 'PV-05',
  'inverter-derating': 'PV-07',
  'inverter-hot': 'PV-07',
  'insulation-low': 'PV-08',
  'comm-loss': 'PV-12',
  'inverter-fault': 'PV-14',
}

export const pvCaseOf = (rule: RuleId) => PV_CASE[rule] ?? null
