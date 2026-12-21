/** Whether a plant tour is open. Plants' own 3D canvases (exteriors, unit and part views) sit behind the tour's
 * full-screen overlay; drawing them would cost the tour frames, so they pause while this is set. */
export const tourOpen = { value: false }
