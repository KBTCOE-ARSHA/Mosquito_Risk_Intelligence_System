import { Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/AppShell';
import { OverviewPage } from './pages/OverviewPage';
import { SitesPage } from './pages/SitesPage';
import { LunchBoxPage } from './pages/LunchBoxPage';
import { AssistantPage } from './pages/AssistantPage';
import { StaffReviewPage } from './pages/StaffReviewPage';

export function App() {
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/sites" element={<SitesPage />} />
        <Route path="/lunchbox" element={<LunchBoxPage />} />
        <Route path="/assistant" element={<AssistantPage key="assistant" />} />
        <Route path="/staff-review" element={<StaffReviewPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  );
}
