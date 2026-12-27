/** One travelling wave. Spatial frequencies are in turns per logical pixel. */
export interface Wave {
  fx: number;
  fy: number;
  amplitude: number;
  cycles: number;
  phase: number;
}

/** Shared periodic field for buoyancy, broken reflections and glints. Time in seconds. */
export function createSurface(period: number, waves: readonly Wave[]) {
  if (!(period > 0 && Number.isFinite(period)) || !waves.length) throw new RangeError('Empty field or invalid period');
  const tau = Math.PI * 2;
  const modes = waves.map(({fx, fy, amplitude, cycles, phase}) => {
    if (!Number.isSafeInteger(cycles) || ![fx, fy, amplitude, phase].every(Number.isFinite)) {
      throw new RangeError('Each mode needs finite coefficients and integer cycles');
    }
    return {kx: tau * fx, ky: tau * fy, amplitude, cycles, phase};
  });
  return (x: number, y: number, seconds: number) => {
    const t = tau * (seconds % period) / period;
    let height = 0, dx = 0, dy = 0;
    for (const m of modes) {
      const a = m.kx * x + m.ky * y + m.phase - m.cycles * t;
      const slope = m.amplitude * Math.cos(a);
      height += m.amplitude * Math.sin(a);
      dx += m.kx * slope;
      dy += m.ky * slope;
    }
    return {height, dx, dy};
  };
}
