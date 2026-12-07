import React, { useState, useEffect } from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import { Container } from './styles';
import Dashboard from './pages/Dashboard';
import NewTranslation from './pages/NewTranslation';
import Processing from './pages/Processing';
import Results from './pages/Results';
import History from './pages/History';
import Settings from './pages/Settings';

function App() {
  return (
    <Router>
      <Container maxWidth="lg">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/new-translation" element={<NewTranslation />} />
          <Route path="/processing" element={<Processing />} />
          <Route path="/results" element={<Results />} />
          <Route path="/history" element={<History />} />
          <Route path="/settings" element={<Settings />} />
        </Routes>
      </Container>
    </Router>
  );
}

export default App;