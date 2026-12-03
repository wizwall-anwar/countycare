import { useMemo, useState } from 'react';

const COLUMNS = [
  { key: 'pk', label: 'Case' },
  { key: 'client_name', label: 'Client' },
  { key: 'case_type', label: 'Type' },
  { key: 'status', label: 'Status' },
  { key: 'opened_at', label: 'Opened' },
];

function StatusTag({ status, label }) {
  return <span className={`usa-tag cc-status cc-status--${status}`}>{label}</span>;
}

export default function Caseload({ data }) {
  const { cases, statuses } = data;
  const [query, setQuery] = useState('');
  const [status, setStatus] = useState('');
  const [sortKey, setSortKey] = useState('opened_at');
  const [sortDir, setSortDir] = useState('desc');

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    let out = cases.filter((c) => {
      if (status && c.status !== status) return false;
      if (!q) return true;
      return (
        c.client_name.toLowerCase().includes(q) ||
        String(c.pk).includes(q) ||
        c.case_type.toLowerCase().includes(q)
      );
    });
    out = [...out].sort((a, b) => {
      let av = a[sortKey];
      let bv = b[sortKey];
      if (sortKey === 'pk') {
        av = Number(av);
        bv = Number(bv);
      }
      if (av < bv) return sortDir === 'asc' ? -1 : 1;
      if (av > bv) return sortDir === 'asc' ? 1 : -1;
      return 0;
    });
    return out;
  }, [cases, query, status, sortKey, sortDir]);

  function toggleSort(key) {
    if (key === sortKey) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      setSortDir('asc');
    }
  }

  return (
    <div>
      <div className="cc-toolbar">
        <div className="usa-form-group cc-field">
          <label className="usa-label" htmlFor="cc-search">
            Search caseload
          </label>
          <input
            className="usa-input"
            id="cc-search"
            type="search"
            placeholder="Client, case type or number"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <div className="usa-form-group cc-field">
          <label className="usa-label" htmlFor="cc-status">
            Status
          </label>
          <select
            className="usa-select"
            id="cc-status"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="">All</option>
            {statuses.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <table className="usa-table usa-table--striped width-full">
        <thead>
          <tr>
            {COLUMNS.map((col) => (
              <th key={col.key} scope="col">
                <button
                  type="button"
                  className="cc-sort"
                  onClick={() => toggleSort(col.key)}
                  aria-label={`Sort by ${col.label}`}
                >
                  {col.label}
                  <span className="cc-arrow" aria-hidden="true">
                    {sortKey === col.key ? (sortDir === 'asc' ? '▲' : '▼') : '↕'}
                  </span>
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((c) => (
            <tr key={c.pk}>
              <td>
                <a className="usa-link" href={`/cases/${c.pk}/`}>
                  #{c.pk}
                </a>
              </td>
              <td>{c.client_name}</td>
              <td>{c.case_type || '—'}</td>
              <td>
                <StatusTag status={c.status} label={c.status_display} />
              </td>
              <td>{c.opened_at}</td>
            </tr>
          ))}
          {rows.length === 0 && (
            <tr>
              <td colSpan={COLUMNS.length}>No cases match.</td>
            </tr>
          )}
        </tbody>
      </table>
      <p className="usa-hint">
        {rows.length} of {cases.length} {cases.length === 1 ? 'case' : 'cases'}
      </p>
    </div>
  );
}
