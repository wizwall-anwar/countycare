import { createRoot } from 'react-dom/client';
import { readData } from './api';
import './styles.css';
import Caseload from './Caseload';
import CaseActions from './CaseActions';

// Each island: a mount <div id> plus a <script type="application/json" id="...-data">
// that Django fills with exactly what the server authorized. If the bundle fails to
// load, the server-rendered fallback inside the mount div stays on screen.
function island(mountId, dataId, Component) {
  const el = document.getElementById(mountId);
  const data = readData(dataId);
  if (el && data) {
    createRoot(el).render(<Component data={data} />);
  }
}

island('caseload-root', 'caseload-data', Caseload);
island('case-actions-root', 'case-actions-data', CaseActions);
