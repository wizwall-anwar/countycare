import { useState } from 'react';
import { postJSON } from './api';

function Alert({ alert }) {
  if (!alert) return null;
  return (
    <div className={`usa-alert usa-alert--${alert.type} usa-alert--slim margin-bottom-2`} role="status">
      <div className="usa-alert__body">
        <p className="usa-alert__text">{alert.text}</p>
      </div>
    </div>
  );
}

export default function CaseActions({ data }) {
  const [notes, setNotes] = useState(data.notes);
  const [status, setStatus] = useState(data.status);
  const [statusLabel, setStatusLabel] = useState(data.status_display);
  const [statusDraft, setStatusDraft] = useState(data.status);
  const [noteDraft, setNoteDraft] = useState('');
  const [alert, setAlert] = useState(null);
  const [busy, setBusy] = useState(false);

  async function addNote(e) {
    e.preventDefault();
    const body = noteDraft.trim();
    if (!body) {
      setAlert({ type: 'warning', text: 'A note cannot be empty.' });
      return;
    }
    setBusy(true);
    try {
      const note = await postJSON(data.note_url, { body });
      setNotes((prev) => [...prev, note]);
      setNoteDraft('');
      setAlert({ type: 'success', text: 'Note added.' });
    } catch (err) {
      setAlert({ type: 'error', text: 'Could not add the note. ' + err.message });
    } finally {
      setBusy(false);
    }
  }

  async function changeStatus(e) {
    e.preventDefault();
    if (statusDraft === status) return;
    setBusy(true);
    try {
      const res = await postJSON(data.status_url, { status: statusDraft });
      setStatus(res.status);
      setStatusLabel(res.status_display);
      setAlert({ type: 'success', text: `Status is now ${res.status_display}.` });
    } catch (err) {
      setAlert({ type: 'error', text: 'Could not change the status. ' + err.message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <Alert alert={alert} />

      <form className="usa-form margin-bottom-3" onSubmit={changeStatus}>
        <label className="usa-label" htmlFor="cc-status-select">
          Status (currently {statusLabel})
        </label>
        <div className="display-flex flex-align-end" style={{ gap: '0.75rem' }}>
          <select
            className="usa-select margin-top-1"
            id="cc-status-select"
            value={statusDraft}
            onChange={(e) => setStatusDraft(e.target.value)}
          >
            {data.statuses.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          <button className="usa-button" type="submit" disabled={busy || statusDraft === status}>
            Change status
          </button>
        </div>
      </form>

      <h2 className="font-heading-lg">Notes</h2>
      {notes.length === 0 && <p>No notes yet.</p>}
      <ul className="usa-list usa-list--unstyled">
        {notes.map((note, i) => (
          <li key={i} className="padding-2 margin-bottom-1 bg-base-lightest radius-md">
            <p className="margin-0">{note.body}</p>
            <p className="margin-0 text-base font-body-2xs">
              {note.author}, {note.created_at}
            </p>
          </li>
        ))}
      </ul>

      <form className="usa-form maxw-full" onSubmit={addNote}>
        <label className="usa-label" htmlFor="cc-note">
          Add a note
        </label>
        <textarea
          className="usa-textarea"
          id="cc-note"
          rows={3}
          value={noteDraft}
          onChange={(e) => setNoteDraft(e.target.value)}
        />
        <button className="usa-button margin-top-2" type="submit" disabled={busy}>
          Add note
        </button>
      </form>
    </div>
  );
}
