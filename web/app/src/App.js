import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Home from './components/site/site';
import Login from './components/login/login';
import Panel from './components/panel/panel';
import Cabinet from './components/cabinet/Cabinet';
import NotFound from './components/notfound/NotFound';
import { RequireAuth, GuestOnly } from './components/auth/guards';

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<GuestOnly><Login /></GuestOnly>} />
        <Route path="/panel" element={<RequireAuth><Panel /></RequireAuth>} />
        <Route path="/cabinet" element={<RequireAuth><Cabinet /></RequireAuth>} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;

