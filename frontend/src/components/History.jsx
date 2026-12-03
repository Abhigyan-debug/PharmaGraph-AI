import { useEffect, useState } from 'react';

import { deleteAccount, deleteCheck, listChecks } from '../api';

function History({ user, onRerun, onDownloadPdf, onAccountDeleted }) {
  const [checks, setChecks] = useState(null);
  const [query, setQuery] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    listChecks().then(setChecks).catch((err) => setError(err.message));
  }, []);

  const remove = async (id) => {
    try {
      await deleteCheck(id);
      setChecks((current) => current.filter((check) => check.id !== id));
    } catch (err) {
      setError(err.message);
    }
  };

  const removeAccount = async () => {
    if (!window.confirm('Delete your account and every saved check? This cannot be undone.')) return;
    try {
      await deleteAccount();
      onAccountDeleted();
    } catch (err) {
      setError(err.message);
    }
  };

  const needle = query.trim().toLowerCase();
  const visibleChecks = needle
    ? checks?.filter((check) => check.drugs.some((drug) => drug.name.toLowerCase().includes(needle)))
    : checks;

  return (
    <section className="sheet" aria-labelledby="history-heading">
      <div className="print-only report-brand">PharmGraph AI · Saved checks</div>
      <div className="history-head">
        <div>
          <h1 id="history-heading">Your checks</h1>
          <p className="hint history-note">
            Signed in as <strong>{user.email}</strong>.
            {checks?.length > 0 && ` ${checks.length} saved ${checks.length === 1 ? 'check' : 'checks'}.`} Only the
            drugs and the time of each check are saved, and only you can see them.
          </p>
        </div>
        <div className="history-head-actions">
          <a className="button secondary" href="#/check">
            New check
          </a>
        </div>
      </div>

      {error && <p className="error-text" role="alert">{error}</p>}
      {!error && !checks && <p className="hint">Loading…</p>}
      {checks?.length === 0 && (
        <p className="hint">
          No saved checks yet. <a href="#/check">Check some drugs</a>.
        </p>
      )}

      {checks?.length > 1 && (
        <div className="history-filter">
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Filter saved checks by drug name…"
            aria-label="Filter saved checks by drug name"
          />
        </div>
      )}

      {visibleChecks?.length === 0 && checks?.length > 0 && (
        <p className="hint">No saved checks match “{query.trim()}”.</p>
      )}

      {visibleChecks?.length > 0 && (
        <ol className="history">
          {visibleChecks.map((check) => (
            <li key={check.id}>
              <div>
                <p className="history-drugs">{check.drugs.map((drug) => drug.name).join(', ')}</p>
                <p className="checked-at">
                  {check.createdAt.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}
                </p>
              </div>
              <div className="history-actions">
                <button type="button" className="secondary" onClick={() => onRerun(check.drugs)}>
                  Check again
                </button>
                <button type="button" className="secondary" onClick={() => onDownloadPdf(check.drugs)}>
                  Download PDF
                </button>
                <button type="button" className="text-button" onClick={() => remove(check.id)}>
                  Delete<span className="visually-hidden"> this check</span>
                </button>
              </div>
            </li>
          ))}
        </ol>
      )}

      <div className="danger-zone">
        <h2>Delete account</h2>
        <p className="hint">Removes your account, your sign-in sessions and every saved check, straight away.</p>
        <button type="button" className="danger" onClick={removeAccount}>
          Delete my account
        </button>
      </div>
      <p className="print-only report-foot">
        PharmGraph AI · Saved interaction check history for {user.email}.
      </p>
    </section>
  );
}

export default History;
