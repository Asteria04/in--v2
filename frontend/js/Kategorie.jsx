// Zarządzanie słownikiem kategorii produktowych.

function Kategorie() {
  const [kategorie, setKategorie] = useState([]);
  const [nowa, setNowa] = useState("");
  const [blad, setBlad] = useState(null);

  async function wczytaj() {
    try {
      setKategorie(await api("/kategorie"));
    } catch (err) {
      setBlad(err.message);
    }
  }

  useEffect(() => { wczytaj(); }, []);

  async function dodaj(e) {
    e.preventDefault();
    setBlad(null);
    try {
      await api("/kategorie", { metoda: "POST", dane: { nazwa: nowa } });
      setNowa("");
      wczytaj();
    } catch (err) {
      setBlad(err.message);
    }
  }

  async function usun(k) {
    const uwaga = k.liczba_pozycji ? `\n${k.liczba_pozycji} pozycji zachowa tę nazwę kategorii.` : "";
    if (!confirm(`Usunąć kategorię „${k.nazwa}”?${uwaga}`)) return;
    try {
      await api(`/kategorie/${k.id}`, { metoda: "DELETE" });
      wczytaj();
    } catch (err) {
      setBlad(err.message);
    }
  }

  return (
    <Card style={{ maxWidth: 640 }}>
      <Card.Header>Słownik kategorii</Card.Header>
      <Card.Body>
        {blad && <Alert variant="danger" dismissible onClose={() => setBlad(null)}>{blad}</Alert>}
        <Form onSubmit={dodaj} className="mb-3">
          <InputGroup>
            <Form.Control placeholder="Nazwa nowej kategorii" value={nowa} maxLength={50}
                          onChange={(e) => setNowa(e.target.value)} />
            <Button type="submit" disabled={!nowa.trim()}>Dodaj</Button>
          </InputGroup>
          <Form.Text>
            Nową kategorię klasyfikator pozna, gdy przypiszesz ją ręcznie do pozycji na fakturze.
          </Form.Text>
        </Form>
        <Table hover size="sm" className="mb-0 align-middle">
          <thead><tr><th>Kategoria</th><th className="text-end">Pozycji</th><th></th></tr></thead>
          <tbody>
            {kategorie.map((k) => (
              <tr key={k.id}>
                <td>{k.nazwa}</td>
                <td className="text-end">{k.liczba_pozycji}</td>
                <td className="text-end">
                  <Button size="sm" variant="outline-danger" onClick={() => usun(k)}>Usuń</Button>
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Card.Body>
    </Card>
  );
}
