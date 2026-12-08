// Pulpit: statystyki, wgrywanie plików (przeciągnij i upuść) oraz lista dokumentów z filtrowaniem.

function Wgrywanie({ onWgrano }) {
  const [aktywna, setAktywna] = useState(false);
  const [czeka, setCzeka] = useState(false);
  const [wyniki, setWyniki] = useState([]);
  const pole = useRef(null);

  async function wyslij(pliki) {
    if (!pliki.length) return;
    const formularz = new FormData();
    for (const plik of pliki) formularz.append("pliki", plik);
    setCzeka(true);
    try {
      setWyniki(await api("/dokumenty", { metoda: "POST", dane: formularz }));
      onWgrano();
    } catch (err) {
      setWyniki([{ nazwa: "", ok: false, komunikat: err.message }]);
    } finally {
      setCzeka(false);
      pole.current.value = "";
    }
  }

  return (
    <Card className="mb-4">
      <Card.Body>
        <div className={"strefa-wgrywania" + (aktywna ? " aktywna" : "")}
             onClick={() => pole.current.click()}
             onDragOver={(e) => { e.preventDefault(); setAktywna(true); }}
             onDragLeave={() => setAktywna(false)}
             onDrop={(e) => { e.preventDefault(); setAktywna(false); wyslij([...e.dataTransfer.files]); }}>
          {czeka
            ? <><Spinner size="sm" className="me-2" />Wysyłanie…</>
            : <>
                <div className="fw-semibold">Przeciągnij faktury tutaj albo kliknij, aby wybrać</div>
                <div className="text-muted small">PDF, JPG lub PNG, do 10 MB i 5 stron, można kilka naraz</div>
              </>}
          <input ref={pole} type="file" multiple hidden accept=".pdf,.jpg,.jpeg,.png"
                 onChange={(e) => wyslij([...e.target.files])} />
        </div>
        {wyniki.map((w, i) => (
          <Alert key={i} variant={w.ok ? "success" : "danger"} className="py-2 mt-2 mb-0 small"
                 dismissible onClose={() => setWyniki(wyniki.filter((_, j) => j !== i))}>
            <strong>{w.nazwa}</strong> {w.nazwa && "– "}{w.komunikat}
          </Alert>
        ))}
      </Card.Body>
    </Card>
  );
}

function Dokumenty({ onOtworz }) {
  const [dokumenty, setDokumenty] = useState([]);
  const [blad, setBlad] = useState(null);
  const [filtrStatus, setFiltrStatus] = useState("");
  const [szukaj, setSzukaj] = useState("");

  async function wczytaj() {
    try {
      setDokumenty(await api("/dokumenty"));
      setBlad(null);
    } catch (err) {
      setBlad(err.message);
    }
  }

  useEffect(() => { wczytaj(); }, []);

  // dopóki coś się przetwarza, odświeżamy listę co 3 sekundy
  const wToku = dokumenty.some((d) => d.status === "PENDING" || d.status === "PROCESSING");
  useEffect(() => {
    if (!wToku) return;
    const t = setInterval(wczytaj, 3000);
    return () => clearInterval(t);
  }, [wToku]);

  async function usun(d) {
    if (!confirm(`Usunąć dokument „${d.filename}”?`)) return;
    try {
      await api(`/dokumenty/${d.id}`, { metoda: "DELETE" });
      wczytaj();
    } catch (err) {
      setBlad(err.message);
    }
  }

  const fraza = szukaj.trim().toLowerCase();
  const widoczne = dokumenty.filter((d) =>
    (!filtrStatus || d.status === filtrStatus) &&
    (!fraza || [d.filename, d.invoice_number, d.seller_nip].some((p) => (p || "").toLowerCase().includes(fraza))));

  const liczba = (s) => dokumenty.filter((d) => d.status === s).length;

  return (
    <>
      <Row className="g-3 mb-4">
        {[["Wszystkie", dokumenty.length, "primary"],
          ["W trakcie", liczba("PENDING") + liczba("PROCESSING"), "info"],
          ["Do weryfikacji", liczba("DONE"), "warning"],
          ["Zatwierdzone", liczba("APPROVED"), "success"],
          ["Błędy", liczba("FAILED"), "danger"]].map(([tytul, ile, kolor]) => (
          <Col key={tytul} xs={6} md>
            <Card className="kafelek h-100">
              <Card.Body>
                <div className={"liczba text-" + kolor}>{ile}</div>
                <div className="text-muted small">{tytul}</div>
              </Card.Body>
            </Card>
          </Col>
        ))}
      </Row>

      <Wgrywanie onWgrano={wczytaj} />

      {blad && <Alert variant="danger">{blad}</Alert>}

      <Card>
        <Card.Body>
          <Row className="g-2 mb-3">
            <Col md={8}>
              <Form.Control placeholder="Szukaj: nazwa pliku, numer faktury, NIP sprzedawcy"
                            value={szukaj} onChange={(e) => setSzukaj(e.target.value)} />
            </Col>
            <Col md={4}>
              <Form.Select value={filtrStatus} onChange={(e) => setFiltrStatus(e.target.value)}>
                <option value="">Wszystkie statusy</option>
                {Object.entries(STATUSY).map(([k, s]) => <option key={k} value={k}>{s.tekst}</option>)}
              </Form.Select>
            </Col>
          </Row>

          <Table hover responsive className="mb-0 align-middle">
            <thead>
              <tr>
                <th>Plik</th><th>Numer</th><th>NIP sprzedawcy</th><th className="text-end">Brutto</th>
                <th>Wgrano</th><th>Status</th><th></th>
              </tr>
            </thead>
            <tbody>
              {widoczne.length === 0 && (
                <tr><td colSpan={7} className="text-center text-muted py-4">
                  {dokumenty.length ? "Brak dokumentów spełniających kryteria" : "Nie wgrano jeszcze żadnych dokumentów"}
                </td></tr>
              )}
              {widoczne.map((d) => (
                <tr key={d.id}>
                  <td>{d.filename}</td>
                  <td>{d.invoice_number || "—"}</td>
                  <td>{d.seller_nip || "—"}</td>
                  <td className="text-end">{zl(d.gross_total)}</td>
                  <td className="small">{data(d.uploaded_at)}</td>
                  <td>
                    <Badge bg={STATUSY[d.status].kolor} text={d.status === "DONE" ? "dark" : undefined}>
                      {d.status === "PROCESSING" && <Spinner size="sm" className="me-1" style={{ width: 10, height: 10 }} />}
                      {STATUSY[d.status].tekst}
                    </Badge>
                    {d.status === "FAILED" && <div className="small text-danger">{d.error_message}</div>}
                  </td>
                  <td className="text-end text-nowrap">
                    <Button size="sm" variant="outline-primary" className="me-1" onClick={() => onOtworz(d.id)}>
                      {d.status === "DONE" ? "Weryfikuj" : "Otwórz"}
                    </Button>
                    <Button size="sm" variant="outline-danger" onClick={() => usun(d)}>Usuń</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card.Body>
      </Card>
    </>
  );
}
