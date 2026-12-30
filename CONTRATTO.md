# Contratto dell'app (per chi sviluppa)

App locale, un solo utente. Python 3.12+, Flask + SQLite, frontend senza build (moduli ES).
Regole: tutto in italiano semplice; **mai inventare valori** (dato assente = `null` nel JSON, `—` a schermo);
niente servizi a pagamento, niente CDN (librerie in `static/vendor`), nessun dato personale verso l'esterno.
La chiave Garmin sta solo in `.env`: mai in log, risposte o errori. Ogni indice calcolato ha una spiegazione.
Commenti pochi e utili.

## File e proprietari
| File | Compito |
|---|---|
| `server.py` | Flask, sicurezza, file statici, avvio |
| `archivio.py` | percorsi, chiave, connessione e schema SQLite |
| `sincronizza.py`, `traccia_fit.py` | scaricamento da Garmin, lettura FIT |
| `analisi.py`, `api_analisi.py` | calcoli e API di lettura |
| `static/index.html`, `base.css`, `comune.js`, `app.js` | guscio, stile, funzioni condivise |
| `static/pagine/<nome>.js` + `<nome>.css` | una pagina ciascuno |
| `strumenti/demo.py` | dati FINTI, solo per le prove |
| `test/` | pytest |

Prova con dati finti: `python strumenti/prova.py` (cartella temporanea, porta 8766). Per scegliere cartella e porta: `GARMIN_APP_DATI=/tmp/demo python strumenti/demo.py` e poi
`GARMIN_APP_DATI=/tmp/demo PORTA=85xx python server.py` (ognuno usi una propria copia di /tmp/demo e una propria porta).

## Database (vedi `archivio.SCHEMA`)
- `attivita(id, inizio, dati_garmin, scaricata_il)`: JSON grezzo SummarizedActivityDTO. Esiste già in chi usa l'app: non cambiarla.
- `tracce(id, stato, dati, letta_il)`: stato `ok|assente|errore`; `dati` = JSON compresso zlib (`archivio.impacca/spacchetta`):
  `{"flussi": {"t":[s dall'inizio], "dist":[m], "lat":[gradi], "lng":[], "quota":[m], "fc":[], "cadenza":[], "potenza":[W], "velocita":[m/s], "temperatura":[°C]}, "giri":[{"n","inizio_s","tempo_s","distanza_m","fc_media","fc_max","velocita_ms","cadenza","potenza_w","dislivello_m"}]}`
  Ogni flusso ha la lunghezza di `t`, con `null` dove manca; un flusso del tutto assente è omesso. Cadenza corsa in passi/min.
- `salute(giorno, fonte, dati_garmin, scaricata_il)`: fonte `giornaliero|sonno|hrv|body_battery|stress|vo2max|peso`, un record per giorno, JSON grezzo di Garmin per quel giorno.
- `profilo(chiave, dati)`: `zone_fc` (lista HeartRateZonesDTO), `impostazioni` (profile settings), `sincronizzazione`.
- `calcoli(id, versione, dati)`: cache dei calcoli per attività.
- `pianificati(id, data, sport, titolo, durata_s, distanza_m, note)`, `obiettivi(id, sport, metrica, periodo, valore)`; sport `tutti` ammesso, metrica `distanza_m|durata_s|dislivello_m|uscite`, periodo `settimana|mese|anno`.

## API
Tutte sotto `/api`. Errori: `{"errore": "messaggio pronto"}` con codice 4xx/5xx. Ogni scrittura richiede l'intestazione `X-App: garmin` (la mette `api()`).
Sport: `corsa|bici|nuoto|cammino|forza|altro`. Unità sempre nel nome del campo.

- `GET /stato` → `{chiave, demo, sincronizzazione:{attiva, fase, fatto, totale, errore, avvisi:[], ultima}, conteggi:{attivita, tracce, giorni_salute}}`
- `POST /chiave {chiave}`; `POST /sincronizza {completa:false}` (parte in sottofondo, si segue da `/stato`)
- `GET /attivita` → `{attivita:[R]}` dalla più recente, tutte.
  R = `{id, nome, tipo, sport, inizio (ISO locale), durata_s, distanza_m, dislivello_m, velocita_ms, fc_media, fc_max, cadenza, potenza_w, calorie, carico, ha_traccia, record (bool), miniatura}`;
  `miniatura` = `[[x,y],…]` ≤ 60 punti in 0..1, proporzioni reali, y verso il basso, o `null`.
  Distanza 0 → `null`.
- `GET /attivita/<id>` → R + `{luogo, vo2max, effetto_aerobico, effetto_anaerobico, potenza_norm_w, quota_min_m, quota_max_m, temperatura_min, temperatura_max, tempo_movimento_s, flussi (come sopra, ≤ 2000 punti), giri, km:[{n, distanza_m, tempo_s, fc_media, dislivello_m}], zone_fc:[{zona:1..5, da, a, secondi}]|null, migliori:[{distanza_m, etichetta, tempo_s, posizione (1 = record)}], percorso:{id, nome, n}|null, precedente, successiva}` (id vicini)
- `GET /riepiloghi?periodo=settimana|mese|anno&sport=` → `{periodi:[{inizio, fine, etichetta, n, durata_s, distanza_m, dislivello_m, carico, per_sport:{sport:{n,durata_s,distanza_m,dislivello_m,carico}}}], confronto:{attuale:{…}, precedente:{…}, giorni}}` periodi dal più vecchio, vuoti compresi; confronto = periodo in corso contro lo stesso numero di giorni del precedente.
- `GET /record` → `{corsa:[{distanza_m, etichetta, tempo_s, attivita_id, data, storia:[{data, tempo_s, attivita_id}]}], bici:[uguale], curva_potenza:{corsa:[{durata_s,potenza_w,attivita_id,data}], bici:[]}, primati:[{etichetta, valore, unita, sport, attivita_id, data}], copertura:{con_traccia, totali}}`; storia = progressione dei record nel tempo.
- `GET /zone?giorni=90&sport=` → `{zone:[{zona, da, a, secondi}], metodo, settimane:[{inizio, secondi:[z1..z5]}], polarizzazione:{facile, media, dura} (quote 0..1)|null}`
- `GET /forma` → `{giorni:[{data, carico, ctl, atl, tsb}], oggi:{ctl, atl, tsb, stato, variazione_ctl_7g}, proiezione:[{data, ctl, atl, tsb}] (14 giorni a riposo), copertura:{con_carico, totali}, soglia:{fc, origine}}`
- `GET /recupero?giorni=90` → `{giorni:[{data, sonno_s, profondo_s, leggero_s, rem_s, sveglio_s, punteggio_sonno, hrv_ms, hrv_base_min, hrv_base_max, hrv_stato, fc_riposo, stress, bb_max, bb_min, vo2max, peso_kg, passi, carico}], medie:{campo:{ultimi7, precedenti28}}}`
- `GET /calendario?da=&a=` → `{attivita:[R senza miniatura], pianificati:[…+ {svolta_id}], }`; `POST /pianificati {data, sport, titolo, durata_s?, distanza_m?, note?}`, `DELETE /pianificati/<id>`
- `GET /obiettivi` → `{obiettivi:[{id, sport, metrica, periodo, valore, attuale, quota_tempo (0..1)}]}`; `POST /obiettivi`, `DELETE /obiettivi/<id>`
- `GET /mappa_calore?sport=` → `{tracce:[{id, sport, data, punti:[[lng,lat],…]}]}` semplificate (≤ 300 punti)
- `GET /percorsi` → `{percorsi:[{id, nome, sport, n, distanza_m, dislivello_m, punti, uscite:[{id, data, tempo_s, velocita_ms, fc_media}]}]}` solo percorsi fatti ≥ 2 volte
- `GET /spiegazioni` → `{chiave:{titolo, breve, formula, dati, limiti}}`; chiavi: `carico, ctl, atl, tsb, zone, polarizzazione, record, curva_potenza, percorsi, recupero, soglia, passo_km`

Le letture basate sui calcoli includono `in_calcolo` (attività ancora da calcolare: finché > 0 i valori sono provvisori). Se cambia `analisi.calcola`, aumentare `VERSIONE`.

## Pagine
`static/pagine/<nome>.js` esporta `titolo` e `async function monta(el, {params, segnale})`, che può restituire una funzione di pulizia.
`params` viene dall'indirizzo (`#/attivita/123` → `["123"]`). Il CSS della pagina è caricato da solo; ogni regola inizia con `.p-<nome>` (classe messa su `el`).
Usare sempre gli aiuti di `comune.js` (formati, `api`, grafici, spiegazioni) e i token di `base.css`: niente colori esadecimali nuovi.
Grafici: mai due assi Y con scale diverse nello stesso grafico; tooltip sempre; testo nei colori del testo.
Testi della pagina dal JSON inseriti con `h()`/textContent, mai con innerHTML. Funziona da 390 px in su; rispetta `prefers-reduced-motion`.
Ogni pagina gestisce tre casi: dati presenti, pochi dati, nessun dato (con cosa fare).

---
# Seconda fase: sei funzioni

Moduli nuovi: calcoli puri in `<nome>.py`, API in `api_<nome>.py` con `api` (Blueprint, nome unico) e `SPIEGAZIONI` (dict, stesso formato di `analisi._s`; chiavi nuove, uniche). `server.py` li registra già.
Per leggere i dati: `from api_analisi import storico, oggi, _pubblica, …` (sola lettura: non modificare `api_analisi.py` né `analisi.py`; `storico()` dà attività, calcoli, soglie, salute; `s.memo(chiave, f)` per risultati che valgono finché i dati non cambiano; includere `in_calcolo`). Traccia intera: `archivio.spacchetta` dalla tabella `tracce`, poi `analisi.ordina_tempo`.
Tabelle nuove in `archivio.SCHEMA`: `gare`, `segmenti`, `passaggi`, colonna `pianificati.origine` (`coach` o NULL).
Menu a due livelli in `app.js`; pagine nuove: `coach`, `efficienza`, `previsioni`, `segmenti`, `sfida` (fuori menu), `anno`.

Testi: **mai aggettivi o participi al maschile o femminile riferiti alla persona** (no «sei pronto/a», «contro te stesso/a», «ti sei allenato»: usare forme neutre).
Aiuti già pronti in `static/pagine/forma.js` (importabili): `cruscotto`, `linea`, `isolati`, `fumetto`, `attendiCalcoli`. Mappe: `static/mappe.js`.

Ogni funzione deve essere bella E onesta sia con `/tmp/demo` (ricco) sia con `/tmp/poco` (scarso). Con dati insufficienti: dire cosa manca e quanto, mai un numero inventato.

## API
- `GET /coach?settimana=YYYY-MM-DD` (lunedì; predefinita: in corso, o la prossima se è domenica) →
  `{oggi:{data, consiglio (riposo|facile|normale|intenso), titolo, perche:[frasi], seduta|null}, settimana:{inizio, fine, tipo (costruzione|scarico|ripresa|avvicinamento|gara), obiettivo:{durata_s, carico|null}, svolto:{durata_s, carico}, perche:[…]}, sedute:[S], segnali:[{chiave, stato (bene|attenzione|neutro|assente), testo}], affidabilita:{livello (bassa|media|buona), motivi:[…]}, preferenze:{giorni:[0..6], sport:[…], durata_max_s, lungo (0..6)|null}, gara|null}`
  S = `{chiave (stabile), data, sport, tipo (facile|lungo|soglia|ripetute|ritmo_gara|recupero|forza), titolo, durata_s, distanza_m|null, zona:{da, a, fc_da, fc_a}|null, struttura:[{testo, durata_s, zona}], perche, stato (proposta|in_calendario|svolta|saltata), pianificato_id|null, svolta_id|null}`
- `PUT /coach/preferenze {…}`; `POST /coach/calendario {settimana, chiavi:[…]}` (idempotente: niente doppioni, non tocca i piani scritti a mano) ; `DELETE /coach/calendario {settimana}` toglie solo quelli del coach non svolti
- `GET /gare` → `{gare:[{id, data, nome, distanza_m, dislivello_m, tempo_obiettivo_s, giorni_mancanti}]}`; `POST /gare` (solo date da oggi in poi, salvo `ripristina: true`, usato da «Annulla»), `DELETE /gare/<id>`. Stanno solo in `api_previsioni.py`
- `GET /previsioni` → `{distanze:[{distanza_m, etichetta, tempo_s, min_s, max_s, passo_s_km, record_s|null, affidabilita, fonti:[{attivita_id, data, distanza_m, tempo_s, peso}]}]|[], motivo|null (se vuoto: cosa manca), metodo:{esponente, origine}, storia:[{data, tempi:{distanza_m: tempo_s}}], prova:{consigliata, testo}|null, gare:[{id, nome, data, distanza_m, tempo_s, min_s, max_s, tempo_obiettivo_s}]}`
- `GET /segmenti?attivita=<id>` (facoltativo) → `{segmenti:[{id, nome, sport, distanza_m, dislivello_m, pendenza, linea:[[lng,lat]], n, migliore:{attivita_id, data, tempo_s}, ultimo:{…, posizione, distacco_s}, qui:[{tempo_s, posizione, inizio_s, fine_s, da_m, a_m}]|assente}]}`
- `GET /segmenti/<id>` → stesso + `{quota:[[m, quota]], passaggi:[{attivita_id, nome, data, tempo_s, posizione, velocita_ms, fc_media, potenza_w, inizio_s, fine_s, da_m, a_m}]}`
- `POST /segmenti/anteprima {attivita_id, da_m, a_m}` → come sopra senza salvare; `POST /segmenti {nome, attivita_id, da_m, a_m}`; `PATCH /segmenti/<id> {nome}`; `DELETE /segmenti/<id>`; `GET /segmenti/suggeriti` → salite e tratti ripetuti da proporre `{suggeriti:[{attivita_id, da_m, a_m, motivo, distanza_m, dislivello_m, pendenza, n, linea}]}`
- `GET /sfida/<a>/<b>?soste=si|no` (predefinito `no`: l'orologio si ferma nelle soste; `esito.altrimenti` dice come finirebbe nell'altro modo) → `{a:{R, colore_ruolo}, b:{R}, comune:{da_m, a_m, distanza_m, quota_a (0..1), quota_b}, tracce:{a:{t,dist,lat,lng,quota,fc,velocita}, b:{…}} (t da 0 all'inizio del tratto comune), distacco:[[m, secondi]] (positivo = b dietro ad a), esito:{vincitore (a|b|pari), secondi}, svolte:[{da_m, a_m, secondi, testo}]}`; 400 con messaggio se i percorsi non coincidono
- `GET /sfida/avversari/<id>` → `{avversari:[{id, nome, data, tempo_s, etichetta (migliore|precedente|…), quota_comune}]}`
- `GET /efficienza?sport=corsa` → `{uscite:[{id, data, nome, ef, fc_media, velocita_ms, velocita_corretta_ms|null, disaccoppiamento|null, temperatura|null, minuti_utili}], tendenza:{variazione_pct, min_pct, max_pct, da, a, n}|null, a_battito:{fc, punti:[{data, velocita_ms, n}]}|null, curva:[{fc, periodi:{recente:{velocita_ms, minuti}, prima:{…}}}], motivo|null, in_calcolo}`

## Pagine e agganci
- In più: `DELETE /coach/preferenze` torna alle scelte ricavate dallo storico; `POST /coach/calendario/ripristina {ids}` annulla un'eliminazione; `POST /segmenti {ripristina: id}` rimette un segmento eliminato.
- L'efficienza tiene i suoi calcoli in `dati/efficienza.db`: si può cancellare, si rifà da solo.
- Avvisi con un tasto: ce n'è uno alla volta (`mostraAvviso` in `comune.js`).
- Rotte: `#/segmenti/<id>`, `#/segmenti/nuovo/<attivita>/<da_m>/<a_m>`, `#/sfida/<a>/<b>`, `#/anno/<anno>`.
- `attivita.js` e `mappe.js`: li modifica solo chi fa la sfida (che aggiunge anche «Crea segmento» sul tratto scelto e l'elenco dei segmenti di quell'uscita).
- `panoramica.js` e `calendario.js`: solo chi fa il coach. `record.js`: solo chi fa le previsioni.

# Terza fase: coach che ascolta e muscoli
File: `sedute.py` (forme delle sedute, prove di efficacia con fonte, esercizi, `scheda`), `atleta.py` (risposte, abitudini, diario, `regole`, percorso, progressi), `muscoli.py` + `api_muscoli.py`,
`static/ologramma.js` + `static/ologramma/corpo.bin` (modello da MakeHuman, licenza CC0; si rifà con `strumenti/ologramma/crea_corpo.py`), pagine `muscoli`, `conoscenza` (dentro `coach`), `diario` (finestre condivise).
Tabella nuova `diario(attivita_id, giorno, dati, scritto_il)`. Nel profilo: `coach_atleta`, `coach_oggi`, `coach_speciali`, `coach_cambi`, `coach_dolori`, `coach_via_libera`.

## Regole che non si trattano
- `atleta.regole` è l'unico ponte tra ciò che si racconta e `coach.ideale`: può solo rendere il piano più prudente o più adatto, mai superare i tetti del motore.
- Un sintomo d'allarme ferma tutto e non scade: riparte solo con `POST /coach/via_libera`. Dolore ≥ 7: stop. 4–6: pausa per gli sport che caricano la zona, finché un racconto più nuovo non dice che è sceso. 1–3: solo facile, si dimentica dopo 10 giorni.
- «Per ora ci si ferma» viene prima di tutto, anche di una gara o di un'uscita già fatta. Chi mostra consigli di salute legge `settimana.fermo` e dice la stessa cosa.
- Ogni seduta ha obiettivo, riscaldamento, parte centrale, recuperi, defaticamento e consigli. Le zone di battito compaiono solo con una soglia nota; lo sforzo da 1 a 10 c'è sempre.
- Ogni prova di efficacia dichiara la sua forza (`buone prove`, `prove limitate`, `indicazione pratica`). Non si aggiungono numeri senza averli letti nella fonte.

## API
- `GET /muscoli?giorni=7|28|90|tutto&sport=` → `{muscoli:[{chiave, nome, dove, gruppo, azione, uso 0–1, per_sport, variazione, ultima, esercizi}], ordine, gruppi, poco_usati, copertura, sport_presenti, …}`
- `GET /coach` in più: `conoscenza{stato: da_fare|in_corso|completa|saltata}`, `sento`, `speciale`, `stato{fermo, sospesi, avvisi, dolore, serve_medico, risposta}`, `diario`, `percorso`, `progressi`, `settimana.fermo`; ogni seduta ha `scheda` e `altre_forme`.
- `GET|PUT|DELETE /coach/atleta` (PUT accetta anche un solo campo), `POST /coach/atleta/stato {stato}`, `PUT|DELETE /coach/oggi {energia, dolore, dove, sintomi, tempo_max_s}`, `POST /coach/via_libera`,
  `PUT /coach/settimana {settimana, ore_max_s, leggera, giorni}`, `POST /coach/altra_forma {chiave}`, `GET|POST|DELETE /diario/<id attività>`, `GET /coach/riassunto?personali=si|no` (testo da copiare a mano: l'app non lo manda a nessuno).
- `GET /coach/piano` → `{obiettivo, partenza:[frasi], suggerimenti:[{passo, testo}], settimane:[{inizio, tipo, fase:{nome, scopo}|null, inizio_dolce, fermo, gara, durata_s, sedute:[{data, sport, titolo, durata_s, dura, stato}]}]}`: il piano intero, le stesse sedute di `GET /coach?settimana=`.

---
# Esplora nuovi percorsi
| File | Compito |
|---|---|
| `strade.py` | scarica e legge i riquadri vettoriali e delle quote, costruisce la rete di strade e sentieri |
| `esplora.py` | calcoli puri: abitudini, ricerca dei giri, voto, gusti, titoli e descrizioni |
| `api_esplora.py` | API, lavoro in sottofondo, `dati/esplora.db` (proposte, giudizi, zone: **da conservare**) |
| `static/pagine/esplora.js` + `.css` | pagina `#/esplora`, sotto Mappa |
| `strumenti/mappa_finta.py` | città finta per le prove senza internet |

Rete: il server Python scarica da `tiles.openfreemap.org` e `s3.amazonaws.com`, gli stessi servizi dello sfondo delle mappe. Escono solo i numeri dei riquadri della zona, mai punti o tracciati.
I riquadri restano in `dati/mappe.db`, che si può cancellare. Se cambia `strade.rete_del_riquadro`, aumentare `strade.VERSIONE`.
Una ricerca parte da sola alla prima apertura e quando ci sono uscite nuove; una proposta ripercorsa per l'80% risulta fatta.

- `GET /esplora?attivita=corsa|trail|bici|gravel|camminata|trekking` → tutto per aprire la pagina; `GET /esplora/lavoro` → avanzamento
- `POST /esplora/cerca {attivita, filtri:{distanza_min (km), distanza_max, dislivello_min (m), dislivello_max, durata_min (min), durata_max, difficolta:[], terreno, forma}, partenza:{lng, lat}|null}`
- `PATCH /esplora/proposte/<id> {preferita?, giudizio? (-1|0|1), motivo?, esclusa?}`; `GET /esplora/proposte/<id>.gpx?inverso=1`; `GET /esplora/proposte/<id>/confronto?con=<attivita>`
- `GET /esplora/strade?attivita=` → `{fatte, nuove, raggio_m}`; `POST /esplora/zone {lng, lat, raggio_m}`, `DELETE /esplora/zone/<id>`; `DELETE /esplora/giudizi?attivita=`

# Quarta fase: assistente per la salute
File: `salute.py` (calcoli puri, senza database), `fonti_salute.py` (bibliografia), `api_salute.py`, `static/pagine/salute.js|css` (`#/salute` in breve, `#/salute/abitudini`; dal piede `#/salute/fonti` e `#/salute/dati`; i vecchi indirizzi delle otto schede rimandano qui), `test/test_salute.py`.
Tabelle `salute_azioni` e `salute_diario`, create da `api_salute`. Nel profilo: `salute_risposte`, `salute_esclusi`.

## Regole che non si trattano
- **Il Coach decide sull'allenamento, Salute no.** Qui si lavora su sonno, stress, pause, luce, caffè e movimento leggero. Se manca forza o attività, l'azione rimanda al Coach, senza sedute né carichi. Con `settimana.fermo`, `serve_medico` o tre segnali negativi oggi, ogni voce con `sforzo` è sospesa e quei giorni non contano nell'aderenza.
- Nessun consiglio da misure con meno di 14 giorni validi su 28. Una differenza conta solo se supera il rumore personale **e** una soglia pratica. Le relazioni sono associazioni, mai cause.
- Al massimo cinque opportunità, due per area, due azioni insieme. Primi segnali dopo 14 giorni, giudizio dopo 28; sotto metà aderenza nessun giudizio.
- Niente diagnosi: `attenzioni` parla solo di valori insoliti che durano settimane e invita a sentire un medico. HRV e battito non diventano mai il segno di una malattia.
- Una fonte entra in `fonti_salute.py` solo dopo averla letta: risultato, limiti, solidità, link e che cosa è stato letto (`letto`). I voti di beneficio, facilità e sostenibilità sono giudizi dell'app e la pagina lo dice.

## API
- `GET /salute` → `{quadro, guida, attenzioni, giornata, abitudini, settimana_tipo, minuti, scoperte, relazioni_provate, opportunita:{principali, altre, in_corso, bene, ignoto}, piano, concluse, imparato, domande, risposte, copertura, non_disponibili, gruppi, fonti, solidita, usi, …}`
- `POST /salute/azioni {chiave}`; `PATCH /salute/azioni/<id>` con `{chiudi:true}`, `{giorni:[0..6]}` o `{gradino:-1|1}` (chiude e apre un'azione nuova, per non mescolare i confronti); `DELETE /salute/azioni/<id>`
- `PUT /salute/diario {azione, giorno, fatto: true|false|null}`; `PUT /salute/risposte {chiave: scelta|null}`; `PUT /salute/dati {esclusi:[gruppi]}`; `DELETE /salute/tutto` (solo ciò che è scritto in questa sezione)

## Riordino (28 dicembre 2026; sottomenu poi ridotti, vedi «Semplificazione»)
- Menu a sei voci in `app.js`: Oggi, Coach (piano, calendario), Attività, Progressi (riepiloghi, record, forma, previsioni, efficienza), Corpo e salute (in breve, muscoli, sonno e recupero, abitudini), Mappa (percorsi, esplora, segmenti). Una voce del sottomenu può contenere la scheda (`salute/abitudini`). Il poster `#/anno` si apre da Riepiloghi. Nessun vecchio indirizzo smette di funzionare.
- Un dato ha una casa sola. Sonno, HRV, battito e stress hanno i grafici in Sonno e recupero: altrove al massimo una riga con il rimando.
- Ogni pagina risponde prima a «che cosa faccio adesso», poi mostra i numeri. Spiegazioni, tabelle e provenienza dei dati stanno in `approfondisci(titolo, sotto, ...)` (`comune.js`), chiuse.
- `#/coach/scelte` apre «Regola il piano».
- Nomi di classe generici in `base.css` (`.scala`, `.scelte`…): non riusarli per altro nelle pagine.

## Motore del piano su misura (28/12/2026)
- `programma.py` dice che cosa deve ottenere ogni settimana (fasi, tipo di seduta intensa, gradino, prova); `coach._su_misura` la riempie. Senza le risposte del colloquio resta la strada precedente in `coach.ideale`.
- La durata di una seduta viene dalle uscite vere di quello sport (`coach.abituale`, mediana di 120 giorni). Un periodo vuoto riduce il numero di sedute e l'intensità, mai la durata.
- Una cosa per volta: o una seduta in più, o sedute più lunghe verso il tempo dichiarato (`minuti`), più piano di corsa. Dopo settimane quasi vuote la prima è tutta facile.
- Possono accorciare una seduta solo: scarico, ripresa, gara, tetto di ore, dolore, segnali del giorno. Il motivo si legge in `perche` o in `partenza`.
- `test/test_programma.py` guarda dodici settimane di persone diverse: va fatto passare a ogni cambio del motore.

## Semplificazione (30/12/2026)
- Il menu tiene solo ciò che si apre spesso. Le pagine di approfondimento si aprono da quella che completano, con `rimando()` (`comune.js`): Previsioni da Record, Efficienza da Forma, Abitudini da In breve, Segmenti da I tuoi percorsi, poster da Riepiloghi. `FUORI_MENU` in `app.js` dice quale voce resta accesa. I vecchi indirizzi valgono ancora.
- Tolti: la griglia dell'anno da Oggi (le stesse uscite sono in Attività, Calendario e Riepiloghi), il miglio dai record (`analisi.NON_MOSTRATE`: resta nei calcoli delle previsioni), il secondo tasto Sfida nella scheda di un'attività.
- Oggi, nei giorni senza seduta, dice quando è la prossima.
- L'app si aggiorna da sola quando ci si torna e l'ultimo scaricamento ha più di tre ore (al massimo un tentativo l'ora, in silenzio, salvo una chiave da rifare). Non ridisegna una pagina dove si sta scrivendo o scegliendo.
- Senza chiave né dati il menu è nascosto: ogni pagina sarebbe vuota.

## Due lingue (28/12/2026)
- Italiano e inglese. Si cambia in fondo a ogni pagina (`POST /api/lingua {lingua: "it"|"en"}`, poi la pagina si ricarica); la scelta sta nel profilo, chiave `lingua`. Alla prima apertura: italiano dove ci sono già attività, altrimenti la lingua del browser.
- I testi nel codice restano in italiano e fanno da chiave. Pagine: `tr("testo")` oppure ``tr`testo con ${valore}` `` da `static/lingua.js`, traduzioni in `static/lingue/en.js`. Python: `tr("testo con {}", valore)` da `lingua.py`, traduzioni in `lingue/en.json`. Nella traduzione i valori sono `{0}`, `{1}`…, in qualsiasi ordine. Senza traduzione il testo resta italiano.
- Mai comporre una frase a pezzi: l'ordine delle parole cambia. Una frase intera per ogni caso. Mai decidere qualcosa leggendo un testo da mostrare: usare un codice.
- Date e numeri: `LOCALE` nelle pagine, `virgola(...)` in Python. Iniziale minuscola dentro una frase: `minuscola(...)`.
- I codici (`corsa`, `facile`, `riposo`…) e i nomi dei blocchi in `struttura` viaggiano sempre in italiano; i nomi dati da chi usa l'app non si traducono.
- Ciò che l'app salva già scritto (sedute in calendario, percorsi proposti, abitudini) porta con sé la lingua; `lingua.rileggi` lo riscrive in quella scelta.
- Un testo nuovo ha sempre la sua traduzione: `python strumenti/testi.py` elenca quelle che mancano, `test/test_lingua.py` controlla anche valori, spazi e numeri. Per avvisi su dolore, sintomi e medico il significato deve essere identico.

## Allenamenti sull'orologio (30/12/2026)
- La Personal API è in sola lettura. La via principale è senza fili: `senza_fili.py` scrive le sedute nel calendario di Intervals.icu, autorizzato da Garmin, che le passa a Garmin Connect. È facoltativa: senza `INTERVALS_API_KEY` nel `.env` non parte nessuna richiesta. Il cavo resta come riserva.
- Che cosa esce: giorno, titolo, durate e limiti di battito delle sole sedute scelte; la frequenza di soglia solo se lì mancano sia soglia sia massima. Mai attività, salute o posizione. Dell'account si leggono solo le impostazioni degli sport, lo stato del collegamento a Garmin e gli eventi dei giorni interessati.
- L'app tocca solo eventi con `external_id` che inizia per `coach-allenamenti:`. Rimandare aggiorna; le sedute future non più previste vengono tolte. Dopo l'invio si controlla che Intervals abbia letto passi e durata: se no la seduta si toglie e lo si dice.
- Testo delle sedute: niente cifre prima della durata, battiti in % della soglia impostata su Intervals. A Garmin arrivano solo i sette giorni seguenti. Forza solo con il cavo.
- `GET /coach/orologio?settimana=` → `{garmin: null|da_collegare|da_accendere|pronto|ignoto, errore, inviate:{chiave: errore|null}, sedute:[{chiave, data, titolo, sport, durata_s, senza_fili, presto}]}`; `POST` stesso indirizzo `{settimana, chiavi}` → `{mandate, tolte, garmin}`. `PUT|DELETE /coach/orologio/chiave`.
- `test/test_senza_fili.py` usa un Intervals.icu finto. Con il servizio vero: provato il 30/12/2026, le sedute arrivano a Garmin Connect in qualche minuto.
- Con il cavo: file FIT di tipo «workout» in `GARMIN/NewFiles`. L'orologio li importa quando si stacca il cavo; finiscono in Allenamenti, non nel suo calendario.
- `orologio.py`: dalla seduta (`struttura`, `zona`, `scheda`) ai passi e al file. Stesse durate e stesso ordine del disegno del coach; le coppie uguali diventano un «ripeti». Battiti solo dove servono: mai in acqua, in riscaldamento, recupero, defaticamento e nei formati brevi. Senza zone resta lo sforzo scritto nelle note. Forza: una serie finisce con il tasto LAP.
- Due modi di copiare: disco (si riconosce da `GarminDevice.xml`) oppure `mtp.py`, il minimo del protocollo MTP su `pyusb`, per gli orologi che macOS non mostra nel Finder. Si aggiungono file e basta: niente letture di allenamenti, sostituzioni o cancellazioni.
- Il nome del file è diverso a ogni invio: alcuni orologi scartano in silenzio un nome già visto.
- `GET /coach/orologio/cavo` → `{orologio: nome|null}`; `POST /coach/orologio/cavo {settimana, chiavi}` → `{mandate}`. `GET /coach/orologio/file?settimana=&chiave=…` scarica il `.fit`, o uno zip se sono più di uno.
- `test/test_orologio.py` rilegge i file con il decoder di Garmin e prova MTP con un orologio finto. Con un orologio vero il passaggio MTP non è ancora stato provato.

## Verdetto, soglia misurata, copia di sicurezza (30/12/2026)

- `verdetto.py` (puro): `giudica(seduta, attività, flussi, giri, isto, zone)` → `esito` (riuscita, troppo_forte, troppo_piano, incompleta, ignoto), una frase, le parti. I tratti si riconoscono solo dai giri; se non combaciano l'esito è `ignoto`, mai una supposizione. Nei tratti sotto i 5 minuti un battito basso non si giudica.
- La seduta con cui si confronta: calendario, poi quella mandata all'orologio (profilo `coach_inviate`), poi la proposta del giorno riconosciuta dal coach (fissata in `coach_confronti` al primo confronto, solo entro 7 giorni e a conoscenza completata).
- Effetto sul piano: `da_ripetere` toglie al `gradino` un passo per ogni seduta intensa non retta nelle ultime 4 settimane, al massimo due. Può solo frenare, mai aumentare. Vale solo dalle settimane dopo; la frase sta in `perche`.
- API: `GET /verdetto/<id>` → `{verdetto: null | {...}}`. In cima all'attività e in una riga su Oggi.
- Test della soglia: seduta `formato: "test_soglia"`, 30 minuti forti; la soglia è la FC media degli ultimi 20. Si mette in calendario solo se `_ostacolo` è vuoto (salute, dolore, livello, uscite recenti, durata) e in un `giorno_adatto`. Il valore si usa solo dopo conferma: profilo `soglie_misurate {sport: {fc, data, attivita_id}}`, con precedenza su Garmin per quello sport; le zone restano di Garmin. `GET/POST/DELETE /coach/soglia`, `POST /coach/soglia/test {sport}`.
- I formati `prova` e `test_soglia` non hanno limiti di battito sull'orologio.
- `copie.py`: una copia al giorno (zip con `garmin.db` ed `esplora.db`, mai `.env`), 7 giornaliere e una al mese per 12 mesi; tocca solo file con il proprio nome. La cartella scelta sta in `dati/copie.json`, fuori dal database. Il ripristino controlla la copia e salva prima lo stato di adesso. Si apre dal fondo della pagina, non dal menu. `GET/POST /copie`, `PUT /copie/luogo`, `GET /copie/<nome>`, `POST /copie/ripristina`.
- `riempi` in `static/comune.js`: come `replaceChildren`, ma salta i valori mancanti.

## Oltrepasso sul telefono (30/12/2026)

- `strumenti/telefono.py` prepara una cartella di soli file (nessun dato, nessuna chiave): pagine, Pyodide e il codice Python in `app.zip`. `telefono/avvio.js` sostituisce `fetch` per `/api/…`, `motore.js` è il motore (una richiesta alla volta), `ponte.py` toglie rete, server e lavori in sottofondo, `cerca.js` è un secondo motore solo per la ricerca di percorsi.
- Percorsi dei file sempre relativi: la versione per telefono non sta alla radice del sito.
- Una modifica si conferma solo dopo che è scritta nella memoria del telefono.
- `telefono/postino.py` gira in uno spazio GitHub privato. In chiaro restano solo date, esito e metà pubblica della chiave del telefono (`stato.json`); i pacchi sono cifrati (ECDH P-256, HKDF, AES-GCM). Mai stampare dati, chiavi o risposte di Garmin. Gli errori sono parole fisse, tradotte da `ponte.GUASTI`.
- `postino.yml` prende il codice da un commit preciso: si cambia solo dopo averlo letto. Il codice GitHub del telefono ha solo Contents in lettura e Actions in scrittura.
- La metà segreta sta in IndexedDB e non si può esportare: con un telefono nuovo il postino butta i vecchi pacchi e riparte da capo.
- Sul telefono non funziona l'invio all'orologio; diario e piano non si uniscono a quelli del computer.
