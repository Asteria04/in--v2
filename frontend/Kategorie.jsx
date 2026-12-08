// Zarządzanie słownikiem kategorii produktowych.

function Kategorie() {
  const [kategorie, setKategorie] = useState([]);
  const [nazwa, setNazwa] = useState("");
  const [opis, setOpis] = useState("");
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
      await api("/kategorie", { metoda: "POST", dane: { name: nazwa, description: opis.trim() || null } });
      setNazwa("");
      setOpis("");
      wczytaj();
    } catch (err) {
      setBlad(err.message);
    }
  }

  async function usun(k) {
    const uwaga = k.item_count ? `\n${k.item_count} pozycji zostanie bez kategorii.` : "";
    if (!confirm(`Usunąć kategorię „${k.name}”?${uwaga}`)) return;
    try {
      await api(`/kategorie/${k.id}`, { metoda: "DELETE" });
      wczytaj();
    } catch (err) {
      setBlad(err.message);
    }
  }

  return (
    <Card style={{ maxWidth: 720 }}>
      <Card.Header>Słownik kategorii</Card.Header>
      <Card.Body>
        {blad && <Alert variant="danger" dismissible onClose={() => setBlad(null)}>{blad}</Alert>}
        <Form onSubmit={dodaj} className="mb-3">
          <InputGroup>
            <Form.Control placeholder="Nazwa nowej kategorii" value={nazwa} maxLength={50}
                          onChange={(e) => setNazwa(e.target.value)} />
            <Form.Control placeholder="Opis (opcjonalnie)" value={opis} maxLength={200}
                          onChange={(e) => setOpis(e.target.value)} />
            <Button type="submit" disabled={!nazwa.trim()}>Dodaj</Button>
          </InputGroup>
          <Form.Text>
            Nową kategorię klasyfikator pozna, gdy przypiszesz ją ręcznie do pozycji na fakturze.
          </Form.Text>
        </Form>
        <Table hover size="sm" className="mb-0 align-middle">
          <thead><tr><th>Kategoria</th><th>Opis</th><th className="text-end">Pozycji</th><th></th></tr></thead>
          <tbody>
            {kategorie.map((k) => (
              <tr key={k.id}>
                <td>{k.name}</td>
                <td className="small text-muted">{k.description || "—"}</td>
                <td className="text-end">{k.item_count}</td>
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
