const WIDTH = 600;
const HEIGHT = 270;
const A = { x: 90, y: 120 };
const B = { x: 510, y: 120 };
const PILL = { x: 300, width: 160, height: 26 };
const MAX_LABEL = 18;

function shorten(name) {
  return name.length > MAX_LABEL ? `${name.slice(0, MAX_LABEL - 1)}…` : name;
}

// The two drugs, a few drugs documented with both, and the predicted link: the overlap a GCN learns from.
function PredictionGraph({ names, pair, shared, sharedCount, probability }) {
  const ys = shared.map((_, i) => (shared.length === 1 ? A.y : 30 + (i * 180) / (shared.length - 1)));
  const left = PILL.x - PILL.width / 2;
  const right = PILL.x + PILL.width / 2;
  const summary = `${names[pair[0]]} and ${names[pair[1]]} both have documented interactions with ${sharedCount} `
    + `drugs, including ${shared.map((drug) => drug.name).join(', ')}. The model predicts a link between them.`;

  return (
    <svg className="prediction-graph" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label={summary}>
      {ys.map((y, i) => (
        <g key={shared[i].id} className="pg-documented">
          <line x1={A.x + 30} y1={A.y} x2={left} y2={y} />
          <line x1={right} y1={y} x2={B.x - 30} y2={B.y} />
        </g>
      ))}
      <path className="pg-predicted" d={`M ${A.x} ${A.y + 30} Q ${PILL.x} 330 ${B.x} ${B.y + 30}`} />
      <text className="pg-predicted-label" x={PILL.x} y={258} textAnchor="middle">
        predicted link · score {probability.toFixed(2)}
      </text>
      {ys.map((y, i) => (
        <g key={shared[i].id} className="pg-partner">
          <rect x={left} y={y - PILL.height / 2} width={PILL.width} height={PILL.height} rx={PILL.height / 2} />
          <text x={PILL.x} y={y + 4} textAnchor="middle">{shorten(shared[i].name)}</text>
        </g>
      ))}
      {[A, B].map((point, i) => (
        <g key={pair[i]} className="pg-drug">
          <circle cx={point.x} cy={point.y} r={30} />
          <text x={point.x} y={point.y - 42} textAnchor="middle">{shorten(names[pair[i]])}</text>
        </g>
      ))}
    </svg>
  );
}

export default PredictionGraph;
