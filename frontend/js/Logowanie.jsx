// Ekran logowania i rejestracji (dwie zakładki, ten sam formularz).

function Logowanie({ onZalogowano, komunikat }) {
  const [tryb, setTryb] = useState("logowanie");
  const [email, setEmail] = useState("");
  const [haslo, setHaslo] = useState("");
  const [blad, setBlad] = useState(null);
  const [info, setInfo] = useState(komunikat);
  const [czeka, setCzeka] = useState(false);

  async function wyslij(e) {
    e.preventDefault();
    setBlad(null);
    setInfo(null);
    setCzeka(true);
    try {
      if (tryb === "rejestracja") {
        await api("/rejestracja", { metoda: "POST", dane: { email, haslo } });
      }
      const odp = await api("/logowanie", { metoda: "POST", dane: { email, haslo } });
      ustawToken(odp.token);
      onZalogowano(odp.email);
    } catch (err) {
      setBlad(err.message);
    } finally {
      setCzeka(false);
    }
  }

  return (
    <Container className="py-5" style={{ maxWidth: 420 }}>
      <h1 className="h3 text-center mb-1">Faktury OCR</h1>
      <p className="text-center text-muted mb-4">Automatyczny odczyt i klasyfikacja faktur</p>
      <Card>
        <Card.Body>
          <Tabs activeKey={tryb} onSelect={(k) => { setTryb(k); setBlad(null); }} className="mb-3" justify>
            <Tab eventKey="logowanie" title="Logowanie" />
            <Tab eventKey="rejestracja" title="Rejestracja" />
          </Tabs>
          {info && <Alert variant="info">{info}</Alert>}
          {blad && <Alert variant="danger">{blad}</Alert>}
          <Form onSubmit={wyslij}>
            <Form.Group className="mb-3">
              <Form.Label>E-mail</Form.Label>
              <Form.Control type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label>Hasło</Form.Label>
              <Form.Control type="password" required minLength={tryb === "rejestracja" ? 6 : undefined}
                            value={haslo} onChange={(e) => setHaslo(e.target.value)} />
              {tryb === "rejestracja" && <Form.Text>Co najmniej 6 znaków.</Form.Text>}
            </Form.Group>
            <Button type="submit" className="w-100" disabled={czeka}>
              {czeka && <Spinner size="sm" className="me-2" />}
              {tryb === "logowanie" ? "Zaloguj" : "Załóż konto"}
            </Button>
          </Form>
        </Card.Body>
      </Card>
    </Container>
  );
}
