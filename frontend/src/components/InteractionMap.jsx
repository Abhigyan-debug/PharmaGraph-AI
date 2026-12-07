const WIDTH = 600;
const HEIGHT = 420;
const RADIUS = 140;
const MAX_LABEL = 16;
const MAX_USE = 24;
const SHORT = { major: 'Major', moderate: 'Moderate', minor: 'Minor', unknown: 'Not graded' };

function layout(drugs) {
  return Object.fromEntries(
    drugs.map((drug, i) => {
      const angle = -Math.PI / 2 + (i * 2 * Math.PI) / drugs.length;
      return [drug.id, { angle, x: WIDTH / 2 + RADIUS * Math.cos(angle), y: HEIGHT / 2 + RADIUS * Math.sin(angle) }];
    }),
  );
}

function shorten(name, max = MAX_LABEL) {
  return name.length > max ? `${name.slice(0, max - 1)}…` : name;
}

// A word on the line itself, so the map reads without the legend.
function EdgeLabel({ a, b, text, className }) {
  const width = text.length * 6.6 + 14;
  return (
    <g className={`edge-label ${className}`} aria-hidden="true">
      <rect x={(a.x + b.x) / 2 - width / 2} y={(a.y + b.y) / 2 - 10} width={width} height={20} rx={10} />
      <text x={(a.x + b.x) / 2} y={(a.y + b.y) / 2 + 1} textAnchor="middle" dominantBaseline="middle">{text}</text>
    </g>
  );
}

// A line that opens its pair's card below: a wide invisible stroke makes the thin line easy to hit.
function Edge({ a, b, className, label, onOpen }) {
  const open = (event) => {
    if (event.type === 'click' || event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onOpen();
    }
  };
  return (
    <g className="edge-link" role="button" tabIndex={0} aria-label={label} onClick={open} onKeyDown={open}>
      <title>{label}</title>
      <line className="edge-hit" x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
      <line className={`edge ${className}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
    </g>
  );
}

// `interactions` must be sorted worst first, so the first one per pair is the line's colour.
function InteractionMap({ drugs, interactions, pairsWithoutRecord, predictions = [], activeId, onSelect, onOpenPair }) {
  const points = layout(drugs);
  const names = Object.fromEntries(drugs.map((drug) => [drug.id, drug.name]));
  const seen = new Set();
  const edges = interactions.filter((item) => {
    const key = item.pair.join('__');
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  const predicted = new Set(predictions.map((item) => item.pair.join('__')));
  const noRecord = pairsWithoutRecord.filter((pair) => !predicted.has(pair.join('__')));
  // With many drugs every label at once is clutter: then only the selected drug's lines are labelled.
  const labelled = ([a, b]) => drugs.length <= 4 || a === activeId || b === activeId;
  const pairName = ([a, b]) => `${names[a]} + ${names[b]}`;

  const summary = `${drugs.length} drugs: ${edges.length} pairs with a documented interaction, `
    + `${predictions.length} flagged by the model, ${noRecord.length} with no record and no model signal.`;

  return (
    <svg className="interaction-map" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="group" aria-label={summary}>
      {noRecord.map(([a, b]) => (
        <line key={`${a}__${b}`} className="edge edge-none" x1={points[a].x} y1={points[a].y} x2={points[b].x} y2={points[b].y}>
          <title>{`${pairName([a, b])}: no record`}</title>
        </line>
      ))}
      {predictions.map((item) => (
        <Edge key={item.pair.join('__')} a={points[item.pair[0]]} b={points[item.pair[1]]} className="edge-predicted"
          label={`${pairName(item.pair)}: model score ${item.probability.toFixed(2)}, unconfirmed. Show details`}
          onOpen={() => onOpenPair(item.pair)} />
      ))}
      {[...edges].reverse().map((item) => (
        <Edge key={item.id} a={points[item.pair[0]]} b={points[item.pair[1]]}
          className={`sev-${item.severity}${item.contraindicated ? ' edge-ci' : ''}`}
          label={`${pairName(item.pair)}: ${SHORT[item.severity]}${item.contraindicated ? ', contraindicated' : ''}. Show details`}
          onOpen={() => onOpenPair(item.pair)} />
      ))}

      {edges.filter((item) => labelled(item.pair)).map((item) => (
        <EdgeLabel key={`label-${item.id}`} a={points[item.pair[0]]} b={points[item.pair[1]]}
          className={`sev-${item.severity}`} text={item.contraindicated ? 'Contraindicated' : SHORT[item.severity]} />
      ))}
      {predictions.filter((item) => labelled(item.pair)).map((item) => (
        <EdgeLabel key={`label-${item.pair.join('__')}`} a={points[item.pair[0]]} b={points[item.pair[1]]}
          className="label-predicted" text={`Model ${item.probability.toFixed(2)}`} />
      ))}

      {drugs.map((drug) => {
        const { angle, x, y } = points[drug.id];
        const cos = Math.cos(angle);
        const sin = Math.sin(angle);
        const anchor = Math.abs(cos) < 0.3 ? 'middle' : cos > 0 ? 'start' : 'end';
        const use = drug.uses?.[0]?.name;
        // Labels above a node at the top, below elsewhere, so the use line never runs into the circle.
        const top = sin < -0.7;
        return (
          <g key={drug.id} className={`node${drug.id === activeId ? ' node-active' : ''}`} onClick={() => onSelect(drug.id)}>
            <title>{`${drug.name}${use ? ` (${use})` : ''}: show structure`}</title>
            <circle cx={x} cy={y} r="13" />
            <text x={x + 24 * cos} y={y + 24 * sin - (top && use ? 14 : 0)} textAnchor={anchor} dominantBaseline="middle">
              {shorten(drug.name)}
            </text>
            {use && (
              <text className="node-use" x={x + 24 * cos} y={y + 24 * sin + (top ? 0 : 16)} textAnchor={anchor}
                dominantBaseline="middle">
                {shorten(use, MAX_USE)}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

export default InteractionMap;
