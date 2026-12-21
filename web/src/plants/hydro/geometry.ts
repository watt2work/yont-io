import type { Channel } from './model'

export type Section = 'waterway' | 'unit'
export type View = Section | 'waterway3d' | 'equipment' | 'exterior'
type Point = [number, number]
type Pin = { channel: Channel; anchor: Point; label: Point; selectedOnly?: boolean }
type Arrow = [number, number, number]

// Coordinates are in percent of each uncropped reference plate. Flow paths use a 1000 × 562 view box.
export const pins: Record<Section, Pin[]> = {
  waterway: [
    { channel: 'headwater_level', anchor: [7, 29], label: [11, 14] },
    { channel: 'turbine_flow', anchor: [30, 48], label: [20, 62] },
    { channel: 'penstock_pressure', anchor: [46, 61], label: [37, 81] },
    { channel: 'active_power', anchor: [63, 38], label: [52, 18] },
    { channel: 'spillway_flow', anchor: [91, 43], label: [87, 21] },
    { channel: 'tailwater_level', anchor: [88, 82], label: [83, 94] },
    { channel: 'net_head', anchor: [62, 68], label: [55, 84], selectedOnly: true },
  ],
  unit: [
    { channel: 'active_power', anchor: [59, 25], label: [74, 15] },
    { channel: 'bearing_temperature', anchor: [59, 42], label: [42, 26] },
    { channel: 'guide_vane_position', anchor: [49, 55], label: [40, 73] },
    { channel: 'penstock_pressure', anchor: [15, 51], label: [15, 32] },
    { channel: 'turbine_flow', anchor: [28, 57], label: [18, 74] },
    { channel: 'tailwater_level', anchor: [91, 85], label: [85, 69] },
  ],
}
export const waterways = {
  waterway: 'M 8 198 C 75 196 118 214 170 221 C 201 221 224 230 247 241 L 445 348 Q 477 368 515 370 L 567 375 Q 601 375 623 386 C 630 397 629 421 633 442 C 638 471 660 486 698 485 Q 785 482 866 476 T 990 466',
  unit: 'M 5 311 C 110 311 215 313 322 317 Q 382 319 430 326 C 462 331 492 338 520 345 Q 568 351 586 369 C 604 389 589 418 619 445 C 658 484 716 492 787 489 T 990 487',
  spill: 'M 862 186 C 874 197 881 216 891 237 L 916 284 Q 931 309 953 319 L 989 326',
}
export const arrows: Record<Section | 'spill', Arrow[]> = {
  waterway: [[118,213,12],[320,281,28],[500,369,5],[631,426,87],[735,484,-2],[903,473,-5]],
  unit: [[135,312,1],[348,319,4],[502,341,15],[602,419,70],[755,489,1],[929,488,0]],
  spill: [[884,223,66],[916,284,60],[958,320,10]],
}
