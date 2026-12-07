import { useState } from 'react';

import { matchPrescription } from '../api';
import { readPrescription } from '../prescription';

// Photo → text (in the browser) → drug names we know → the user adds each one they confirm.
function PrescriptionReader({ isSelected, full, onAdd }) {
  const [state, setState] = useState({ step: 'idle' });
  const busy = state.step === 'reading' || state.step === 'matching';

  const read = async (event) => {
    const [file] = event.target.files;
    event.target.value = ''; // so the same photo can be chosen again
    if (!file) return;
    setState({ step: 'reading', progress: 0 });
    try {
      const text = await readPrescription(file, (progress) => setState({ step: 'reading', progress }));
      setState({ step: 'matching' });
      setState({ step: 'done', found: text.trim() ? await matchPrescription(text) : [] });
    } catch (error) {
      setState({ step: 'error', message: error.message || 'The photo could not be read.' });
    }
  };

  return (
    <div className="rx-photo">
      <label className={`secondary pill rx-photo-button${busy ? ' is-busy' : ''}`}>
        <input type="file" accept="image/*" className="visually-hidden" onChange={read} disabled={busy} />
        Read a prescription photo
      </label>
      <p className="hint">
        The photo stays on your device; only the words read from it are sent, to find drug names. Handwriting is
        often misread, so check each drug before you add it.
      </p>

      <p className="hint" role="status">
        {state.step === 'reading' && `Reading the photo… ${Math.round(state.progress * 100)}%`}
        {state.step === 'matching' && 'Looking up drug names…'}
        {state.step === 'done' && state.found.length === 0 &&
          'No drug from our list was found in the photo. Type the names in instead.'}
        {state.step === 'done' && state.found.length > 0 &&
          `Found ${state.found.length} ${state.found.length === 1 ? 'drug' : 'drugs'}. Add the ones on your prescription.`}
      </p>
      {state.step === 'error' && <p className="error-text" role="alert">{state.message}</p>}

      {state.step === 'done' && state.found.length > 0 && (
        <ul className="rx-found" aria-label="Drugs found in the photo">
          {state.found.map((drug) => (
            <li key={drug.id}>
              <span className="line-name">
                {drug.name}
                {drug.readAs !== drug.name.toLowerCase() && <span className="option-note">read as “{drug.readAs}”</span>}
                {drug.summary && <span className="line-summary">{drug.summary}</span>}
              </span>
              <button type="button" className="text-button" disabled={isSelected(drug) || full} onClick={() => onAdd(drug)}>
                {isSelected(drug) ? 'Added' : 'Add'}
                <span className="visually-hidden"> {drug.name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default PrescriptionReader;
