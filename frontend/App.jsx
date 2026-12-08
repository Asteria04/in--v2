// Główny komponent: pilnuje, czy użytkownik jest zalogowany, i przełącza widoki.

function App() {
  const [email, setEmail] = useState(null);
  const [sprawdzono, setSprawdzono] = useState(false);
  const [komunikat, setKomunikat] = useState(null);
  const [widok, setWidok] = useState({ nazwa: "dokumenty" });

  // przy starcie: czy zapisany token jest jeszcze ważny?
  useEffect(() => {
    if (!pobierzToken()) { setSprawdzono(true); return; }
    api("/ja").then((u) => setEmail(u.email)).catch(() => {}).finally(() => setSprawdzono(true));
  }, []);

  // api.js wysyła to zdarzenie po odpowiedzi 401 (sesja wygasła po 30 min od zalogowania)
  useEffect(() => {
    const wygasla = () => { setEmail(null); setKomunikat("Sesja wygasła – zaloguj się ponownie."); };
    window.addEventListener("sesja-wygasla", wygasla);
    return () => window.removeEventListener("sesja-wygasla", wygasla);
  }, []);

  async function wyloguj() {
    try { await api("/wylogowanie", { metoda: "POST" }); } catch {}
    ustawToken(null);
    setEmail(null);
    setKomunikat(null);
    setWidok({ nazwa: "dokumenty" });
  }

  if (!sprawdzono) return null;
  if (!email) {
    return <Logowanie komunikat={komunikat}
                      onZalogowano={(e, token) => { ustawToken(token); setEmail(e); setKomunikat(null); }} />;
  }

  return (
    <>
      <Navbar variant="dark" expand="sm" className="navbar-rozowa mb-4">
        <Container fluid>
          <Navbar.Brand href="#" onClick={() => setWidok({ nazwa: "dokumenty" })}><Logo /> Faktury OCR</Navbar.Brand>
          <Navbar.Toggle />
          <Navbar.Collapse>
            <Nav className="me-auto" activeKey={widok.nazwa === "weryfikacja" ? "dokumenty" : widok.nazwa}>
              <Nav.Link eventKey="dokumenty" onClick={() => setWidok({ nazwa: "dokumenty" })}>Dokumenty</Nav.Link>
              <Nav.Link eventKey="kategorie" onClick={() => setWidok({ nazwa: "kategorie" })}>Kategorie</Nav.Link>
            </Nav>
            <Navbar.Text className="me-3">{email}</Navbar.Text>
            <Button size="sm" variant="outline-light" onClick={wyloguj}>Wyloguj</Button>
          </Navbar.Collapse>
        </Container>
      </Navbar>
      <Container fluid className="pb-5 px-3 px-md-4">
        {widok.nazwa === "dokumenty" && <Dokumenty onOtworz={(id) => setWidok({ nazwa: "weryfikacja", id })} />}
        {widok.nazwa === "weryfikacja" && <Weryfikacja id={widok.id} onWroc={() => setWidok({ nazwa: "dokumenty" })} />}
        {widok.nazwa === "kategorie" && <Kategorie />}
      </Container>
    </>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
