import { BrowserRouter, Routes, Route } from 'react-router-dom';
import Home from './components/site/site';
import Login from './components/login/login';
import Panel from './components/panel/panel';
import Cabinet from './components/cabinet/Cabinet';

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/panel" element={<Panel />} />
        <Route path="/cabinet" element={<Cabinet />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;

