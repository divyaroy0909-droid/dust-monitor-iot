// Small dependency-free SVG line chart.
// spec = { title, x: [labels], series: [{ name, values }], note }
// Each series is scaled to its own max. Series 0 gets the LEFT y-axis,
// series 1 gets the RIGHT y-axis (dust on the left, gas % on the right).

const COLORS = ['#0b3d6b', '#c2410c'];

function unitOf(name = '') {
  const i = name.lastIndexOf(' ');
  return i > 0 ? name.slice(i + 1) : '';
}

export default function MiniChart({ spec, height = 150 }) {
  if (!spec || !spec.x || !spec.x.length || !spec.series || !spec.series.length) return null;

  const W = 560;
  const H = height;
  const hasRight = spec.series.length > 1;
  const PL = 36, PR = hasRight ? 36 : 12, PT = 14, PB = 18;
  const iw = W - PL - PR;
  const ih = H - PT - PB;
  const n = spec.x.length;

  const xs = (i) => PL + (n === 1 ? iw / 2 : (i * iw) / (n - 1));

  const maxima = spec.series.map((s) => Math.max(1e-6, ...s.values.map((v) => Number(v) || 0)));
  const ys = (v, max) => PT + ih - ((Number(v) || 0) / max) * ih;

  const path = (values, max) =>
    values.map((v, i) => `${i === 0 ? 'M' : 'L'}${xs(i).toFixed(1)},${ys(v, max).toFixed(1)}`).join(' ');

  const labelIdx = n <= 2 ? [0, n - 1] : [0, Math.floor((n - 1) / 2), n - 1];

  const ticks = [0, 0.5, 1];
  const fmt = (v) => (v >= 100 ? Math.round(v) : Math.round(v * 10) / 10);

  return (
    <figure className="chart">
      <figcaption className="chart__title">{spec.title}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" height={H} role="img" aria-label={spec.title}>
        {/* grid */}
        {ticks.map((f) => (
          <line key={f} x1={PL} x2={W - PR} y1={PT + ih * (1 - f)} y2={PT + ih * (1 - f)}
            stroke="rgba(18,38,58,.10)" strokeWidth="1" />
        ))}
        {/* left axis — series 0 (dust) */}
        <line x1={PL} x2={PL} y1={PT} y2={PT + ih} stroke="rgba(18,38,58,.25)" strokeWidth="1" />
        {ticks.map((f) => (
          <text key={'l' + f} x={PL - 4} y={PT + ih * (1 - f) + 3} fontSize="9" fill={COLORS[0]}
            textAnchor="end" fontFamily="monospace">
            {fmt(maxima[0] * f)}
          </text>
        ))}
        <text x={PL - 4} y={PT - 4} fontSize="9" fill={COLORS[0]} textAnchor="end" fontFamily="monospace">
          {unitOf(spec.series[0].name)}
        </text>

        {/* right axis — series 1 (gas %) */}
        {hasRight && (
          <>
            <line x1={W - PR} x2={W - PR} y1={PT} y2={PT + ih} stroke="rgba(18,38,58,.25)" strokeWidth="1" />
            {ticks.map((f) => (
              <text key={'r' + f} x={W - PR + 4} y={PT + ih * (1 - f) + 3} fontSize="9" fill={COLORS[1]}
                textAnchor="start" fontFamily="monospace">
                {fmt(maxima[1] * f)}
              </text>
            ))}
            <text x={W - PR + 4} y={PT - 4} fontSize="9" fill={COLORS[1]} textAnchor="start" fontFamily="monospace">
              {unitOf(spec.series[1].name)}
            </text>
          </>
        )}

        {/* lines */}
        {spec.series.map((s, si) => (
          <path key={s.name + si} d={path(s.values, maxima[si])} fill="none"
            stroke={COLORS[si % COLORS.length]} strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
        ))}

        {/* x labels */}
        {labelIdx.map((i) => (
          <text key={i} x={xs(i)} y={H - 3} fontSize="10" fill="#5b6b7c"
            textAnchor={i === 0 ? 'start' : i === n - 1 ? 'end' : 'middle'} fontFamily="monospace">
            {spec.x[i]}
          </text>
        ))}
      </svg>
      <div className="chart__legend">
        {spec.series.map((s, si) => (
          <span key={s.name + si}>
            <i style={{ background: COLORS[si % COLORS.length] }} />
            {s.name} <b>max {maxima[si]}</b>
          </span>
        ))}
        {spec.note && <em>{spec.note}</em>}
      </div>
    </figure>
  );
}
