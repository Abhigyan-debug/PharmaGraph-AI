import { useEffect, useState } from 'react';

import { AiSummary } from './DrugPage';
import InteractionMap from './InteractionMap';
import MoleculePanel from './MoleculePanel';
import PredictionGraph from './PredictionGraph';

const SOURCE_NAMES = { tdc: 'TDC (DrugBank DDI)' };
const ORDER = ['major', 'moderate', 'minor', 'unknown'];
const LABELS = {
  major: 'Major',
  moderate: 'Moderate',
  minor: 'Minor',
  unknown: 'Severity not reported',
};

function SeverityMark({ level }) {
  return (
    <svg className={`mark sev-${level}`} viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
      {level === 'major' && <circle cx="8" cy="8" r="6.5" fill="currentColor" />}
      {level === 'moderate' && (
        <>
          <path d="M8 1.5a6.5 6.5 0 0 0 0 13z" fill="currentColor" />
          <circle cx="8" cy="8" r="5.75" fill="none" stroke="currentColor" strokeWidth="1.5" />
        </>
      )}
      {level === 'minor' && <circle cx="8" cy="8" r="5.75" fill="none" stroke="currentColor" strokeWidth="1.5" />}
      {level === 'unknown' && (
        <circle cx="8" cy="8" r="5.75" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="2.5 2" />
      )}
    </svg>
  );
}

function downloadReport(checkedAt) {
  const title = document.title;
  document.title = `PharmGraph AI interaction report ${checkedAt.toLocaleDateString('en-CA')}`;
  window.print();
  document.title = title;
}

function rank(item) {
  return (item.contraindicated ? -1 : 0) + ORDER.indexOf(item.severity);
}

const NOT_SCORED = {
  drug_not_in_model: 'not in the model’s graph',
  too_few_known_interactions: 'too few known interactions for the model to judge',
};

// Plain words for a patient: what each band means and what to do about it.
const BAND_TEXT = {
  high: ['Strong signal', 'The model sees a strong pattern pointing to an interaction. Ask your pharmacist about this pair.'],
  medium: ['Moderate signal', 'The model sees a clear pattern pointing to an interaction. Worth mentioning to your pharmacist.'],
  low: ['Weak signal', 'The model leans slightly towards an interaction. Mention it if you are already talking to your pharmacist.'],
};
const BAND_ORDER = ['low', 'medium', 'high'];

// A 0.5–1 bar split into the three bands, with a marker at the score.
function ScoreMeter({ value, bands }) {
  const at = (x) => `${((x - 0.5) / 0.5) * 100}%`;
  const ends = [...BAND_ORDER.slice(1).map((band) => bands[band]), 1];
  return (
    <div className="score-meter" role="img" aria-label={`Model score ${value.toFixed(2)} on a scale from 0.50 to 1`}>
      <div className="score-track">
        {BAND_ORDER.map((band, i) => (
          <span key={band} className={`score-zone zone-${band}`} style={{ left: at(bands[band]), width: `calc(${at(ends[i])} - ${at(bands[band])})` }}>
            {band}
          </span>
        ))}
        <span className="score-marker" style={{ left: at(value) }} />
      </div>
      <div className="score-scale" aria-hidden="true">
        <span>0.50</span>
        <span>1.00</span>
      </div>
    </div>
  );
}

function PredictionCard({ item, names, bands }) {
  const [title, advice] = BAND_TEXT[item.band];
  const [a, b] = item.pair;
  return (
    <li className="note note-predicted prediction" data-pair={item.pair.join('__')}>
      <h3 className="note-pair">
        {names[a]}
        <span className="swap" aria-hidden="true">+</span>
        <span className="visually-hidden"> and </span>
        {names[b]}
      </h3>
      <div className="prediction-body">
        <div className="prediction-score">
          <p className={`prediction-band band-${item.band}`}>
            <strong>{title}</strong>
            <span className="num">{item.probability.toFixed(2)}</span>
          </p>
          <ScoreMeter value={item.probability} bands={bands} />
          <p>{advice}</p>
          <p className="hint">{item.explanation}</p>
        </div>
        <figure className="prediction-figure">
          <PredictionGraph names={names} pair={item.pair} shared={item.shared} sharedCount={item.sharedCount} probability={item.probability} />
          <figcaption>
            <span className="pg-key pg-key-documented">documented interaction</span>
            <span className="pg-key pg-key-predicted">model prediction</span>
            <span>
              {names[a]} has {item.knownPartners[0]} documented partners and {names[b]} has {item.knownPartners[1]};{' '}
              <strong>{item.sharedCount}</strong> interact with both
              {item.sharedCount > item.shared.length && ` (${item.shared.length} shown)`}. The GCN learns from
              this kind of overlap in the interaction network: the more two drugs share, the closer they sit.
            </span>
          </figcaption>
        </figure>
      </div>
    </li>
  );
}

// Model output only: no severity, and kept out of the documented list above.
function Predictions({ predicted, pairName, names }) {
  if (!predicted) return null;
  if (predicted.error) {
    return (
      <p className="hint">
        Model predictions aren’t available right now. The documented interactions above are not affected.
      </p>
    );
  }
  const { predictions, notScored, belowThreshold } = predicted;
  // The model only scores pairs without a record, so a list where every pair is documented has nothing to add.
  if (predictions.length + notScored.length + belowThreshold.length === 0) {
    return (
      <p className="hint">
        Every pair in this check already has a documented interaction above, so there is nothing for the model to
        predict. It only scores pairs that have no record in our sources.
      </p>
    );
  }
  return (
    <>
      <p>
        The graph neural network scores pairs that have no record in our sources, from the pattern of known
        interactions around each drug. Nobody has confirmed its predictions, and it gives no severity.{' '}
        <a href="#/about/limitations">Where the model is weak</a>
      </p>
      {predictions.length === 0 ? (
        <p className="hint">The model flags none of the undocumented pairs.</p>
      ) : (
        <>
          {/* shortcut: the 98 / 95 / 89 are copied from ml/experiments/confidence_bands.json (2026-11-20);
              update them after a retrain, or send them from /predict if retraining becomes routine. */}
          <details className="how-sure">
            <summary>How sure is the model?</summary>
            <p>
              The score runs from 0.50 to 1. It is not a percentage chance and not a severity. We tested the model
              on pairs whose answer we knew: of the pairs it put in the <strong>high</strong> band, about 98 in 100
              really interacted; in the <strong>medium</strong> band or above, about 95 in 100; across every pair
              above 0.50, about 89 in 100.
            </p>
            <p>
              That test had as many interacting as non-interacting pairs. Among all real drug combinations
              interactions are rarer, so the real share is lower. Treat a prediction as a question to ask, not an
              answer.
            </p>
          </details>
          <ol className="notes">
            {predictions.map((item) => (
              <PredictionCard key={item.pair.join('__')} item={item} names={names} bands={predicted.bands} />
            ))}
          </ol>
        </>
      )}
      {belowThreshold.length > 0 && (
        <p className="hint">
          No signal from the model for {belowThreshold.map(pairName).join(', ')}. That is not proof the
          combination is safe.
        </p>
      )}
      {notScored.length > 0 && (
        <ul className="no-record not-scored">
          {notScored.map(({ pair, reason }) => (
            <li key={pair.join('__')}>
              {pairName(pair)} <span className="hint">— not scored: {NOT_SCORED[reason]}</span>
            </li>
          ))}
        </ul>
      )}
      {predictions.length > 0 && <p className="warning-line">{predictions[0].disclaimer}</p>}
    </>
  );
}

// From the map: bring the pair's card into view and flash it, so the reader sees which one it is.
function openPair(pair) {
  const card = document.querySelector(`[data-pair="${pair.join('__')}"]`);
  if (!card) return;
  card.scrollIntoView({ behavior: 'smooth', block: 'center' });
  card.classList.remove('is-flashed');
  void card.offsetWidth; // restart the animation when the same card is opened twice
  card.classList.add('is-flashed');
}

function ResultsPanel({ report }) {
  const [activeId, setActiveId] = useState(report?.drugs[0].id);

  useEffect(() => {
    if (!report?.autoPrint) return;
    const timer = setTimeout(() => downloadReport(report.checkedAt), 250);
    return () => clearTimeout(timer);
  }, [report]);

  if (!report) {
    return (
      <section className="sheet empty">
        <h1>No check yet</h1>
        <p>
          Results appear here after you check a list of drugs. <a href="#/check">Start a check</a>.
        </p>
      </section>
    );
  }

  const names = Object.fromEntries(report.drugs.map((drug) => [drug.id, drug.name]));
  const pairName = ([a, b]) => `${names[a]} + ${names[b]}`;
  const interactions = [...report.interactions].sort((a, b) => rank(a) - rank(b));
  const count = (test) => interactions.filter(test).length;
  const summary = [
    [count((i) => i.contraindicated), 'contraindicated'],
    ...ORDER.map((level) => [count((i) => i.severity === level), LABELS[level].toLowerCase()]),
    [report.pairsWithoutRecord.length, 'no record'],
  ].filter(([n]) => n > 0);

  const checkedAt = report.checkedAt.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });

  return (
    <section className="sheet report" aria-labelledby="results-heading">
      <p className="print-only report-brand">PharmGraph AI · Interaction report</p>
      <div className="results-head">
        <div>
          <h1 id="results-heading">Interaction check</h1>
          <p className="checked-list">
            {report.drugs.map((drug) => drug.name).join(', ')}
          </p>
          <p className="checked-at">Checked {checkedAt}</p>
        </div>
        <div className="results-actions">
          {report.saved && <a className="secondary pill" href="#/check">Edit list</a>}
          <button type="button" className="primary pill" onClick={() => downloadReport(report.checkedAt)}>
            Download PDF
          </button>
        </div>
      </div>

      {report.saved === false && (
        <p className="unsaved-note">
          This check isn’t saved. <a href="#/register">Create an account</a> to keep a private history and open drug pages.
        </p>
      )}

      <p className="tally">
        <span className="num">{report.pairsChecked}</span> {report.pairsChecked === 1 ? 'pair' : 'pairs'} checked
        {summary.map(([n, label]) => (
          <span key={label}>
            {' · '}
            <span className="num">{n}</span> {label}
          </span>
        ))}
      </p>

      <p className="advice">
        Don’t stop or change a drug on your own. Share these results with your doctor or pharmacist.
      </p>

      <section className="drug-uses" aria-labelledby="uses-heading">
        <h2 id="uses-heading" className="section-title">What these drugs are for</h2>
        <ul>
          {report.drugs.map((drug) => (
            <li key={drug.id}>
              <strong>{drug.name}</strong>
              {drug.uses?.length || drug.conditions?.length || drug.explanation ? (
                <span className="use-detail">
                  {drug.explanation && <AiSummary explanation={drug.explanation} />}
                  {drug.conditions?.length > 0 && (
                    <span><b>May treat:</b> {drug.conditions.join(', ')}</span>
                  )}
                  {drug.uses?.length > 0 && (
                    <span className="use-tags">
                      {drug.uses.map((use) => <span key={use.name} className="tag">{use.name}</span>)}
                    </span>
                  )}
                  {!drug.explanation && drug.uses?.[0]?.note && <span className="hint">{drug.uses[0].note}</span>}
                </span>
              ) : (
                <span className="hint">Our sources list no use for this drug.</span>
              )}
            </li>
          ))}
        </ul>
        <p className="fine-print">
          Drug classes from MeSH and conditions from MED-RT (U.S. National Library of Medicine); the AI summaries reword
          only those facts. What each drug is used for in general, not advice on what to take.
        </p>
      </section>

      <div className="viz-grid">
        <section className="panel map-panel" aria-labelledby="map-heading">
          <div className="panel-head">
            <h2 id="map-heading">Interaction map</h2>
          </div>
          <p className="hint map-hint">Click a line to read that pair below; click a drug to see its structure.</p>
          <InteractionMap
            drugs={report.drugs}
            interactions={interactions}
            pairsWithoutRecord={report.pairsWithoutRecord}
            predictions={report.predicted?.predictions ?? []}
            activeId={activeId}
            onSelect={setActiveId}
            onOpenPair={openPair}
          />
          <ul className="legend" aria-label="Severity key">
            {ORDER.map((level) => (
              <li key={level} className={`sev-${level}`}>
                <SeverityMark level={level} />
                {LABELS[level]}
              </li>
            ))}
            <li className="legend-predicted">
              <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
                <path d="M1 8h14" stroke="currentColor" strokeWidth="2" strokeDasharray="4 3" />
              </svg>
              Model prediction
            </li>
            <li className="legend-none">
              <svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
                <path d="M1 8h14" stroke="currentColor" strokeWidth="1.5" strokeDasharray="2.5 2" />
              </svg>
              No record
            </li>
          </ul>
        </section>
        <MoleculePanel drugs={report.drugs} activeId={activeId} onSelect={setActiveId} />
      </div>

      <h2 className="section-title">Documented interactions</h2>
      {interactions.length === 0 ? (
        <p className="hint">None of the pairs has a documented interaction in our sources.</p>
      ) : (
        <ol className="notes">
          {interactions.map((item) => (
            <li key={item.id} className={`note note-${item.severity}`} data-pair={item.pair.join('__')}>
              <h3 className="note-pair">
                {names[item.pair[0]]}
                <span className="swap" aria-hidden="true">⇄</span>
                <span className="visually-hidden"> and </span>
                {names[item.pair[1]]}
              </h3>
              <dl className="note-rows">
                <div>
                  <dt>Description</dt>
                  <dd>{item.description}</dd>
                </div>
                <div>
                  <dt>Severity</dt>
                  <dd className="note-grade">
                    <span className={`grade sev-${item.severity}`}>
                      <SeverityMark level={item.severity} />
                      {LABELS[item.severity]}
                    </span>
                    {item.contraindicated && <span className="stamp">Contraindicated</span>}
                  </dd>
                </div>
                <div>
                  <dt>Severity source</dt>
                  <dd>{item.severityRaw ?? 'none'}</dd>
                </div>
                <div>
                  <dt>Interaction source</dt>
                  <dd>{SOURCE_NAMES[item.source] ?? item.source}</dd>
                </div>
                <div>
                  <dt>Ref.</dt>
                  <dd className="num">{item.id}</dd>
                </div>
              </dl>
            </li>
          ))}
        </ol>
      )}

      {report.pairsWithoutRecord.length > 0 && (
        <>
          <h2 className="section-title">No record in our sources</h2>
          <p className="warning-line">
            Not finding a record does not mean a combination is safe. Ask a pharmacist or doctor.
          </p>
          <ul className="no-record">
            {report.pairsWithoutRecord.map((pair) => (
              <li key={pair.join('__')}>{pairName(pair)}</li>
            ))}
          </ul>
        </>
      )}

      <div className="predicted" aria-labelledby="predicted-heading">
        <h2 id="predicted-heading" className="section-title">
          Predicted by the model <span className="tag">Unconfirmed</span>
        </h2>
        <Predictions predicted={report.predicted} pairName={pairName} names={names} />
      </div>

      <p className="print-only report-foot">
        Generated by PharmGraph AI on {checkedAt}. Decision support only; it does not replace advice from
        a doctor or pharmacist. A pair with no record may still interact.
      </p>
    </section>
  );
}

export default ResultsPanel;
