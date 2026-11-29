import React, { useEffect, useState } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";

import { api } from "./api";
import { Layout } from "./components/Layout";
import { DocsComparisonPage } from "./pages/DocsComparisonPage";
import { ExperimentsPage } from "./pages/ExperimentsPage";
import { OverviewPage } from "./pages/OverviewPage";
import { ResultsPage } from "./pages/ResultsPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TranscriptsPage } from "./pages/TranscriptsPage";

export const App: React.FC = () => {
  const [mockMode, setMockMode] = useState(false);

  useEffect(() => {
    api
      .getSettings()
      .then((s) => setMockMode(s.llm.mock_llm))
      .catch(() => undefined);
  }, []);

  return (
    <BrowserRouter>
      <Layout mockMode={mockMode}>
        <Routes>
          <Route path="/" element={<OverviewPage />} />
          <Route path="/experiments" element={<ExperimentsPage />} />
          <Route path="/transcripts" element={<TranscriptsPage />} />
          <Route path="/activity" element={<TranscriptsPage />} />
          <Route path="/results" element={<ResultsPage />} />
          <Route path="/docs" element={<DocsComparisonPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
};

export default App;
