# RD-QSYS-01D3 — delta diagnostico di sola revisione

Baseline D2: 8a5fab41e9621748faf1700d73ce8479b1081d31. README.md e RAPPORTO.md descrivono quella baseline storica, non il delta D3. Il manifesto SHA256SUMS-REVIEW-SUBSET è aggiornato per i tre file del delta. La versione originale è conservata nel commit baseline.

COP-01: confronto JSON ricorsivo con tipi esatti. COP-02: casi di catene malformate con autorità sintetica ricalcolata soltanto nei test; verifica del motivo del rifiuto e quattro mutazioni mirate. Il verificatore V6 originale e le prove precedenti restano invariati.

Evidenze del proponente, non attestazioni indipendenti: RED 14 difformità (4 accettazioni indebite); GREEN 136/136 precedenti + 7/7 nuovi metodi (29 scenari); 4/4 mutazioni intercettate. Fascicolo riproducibile RD-QSYS-01D3.zip SHA-256 cedfdc309b48b74a8ec4a63090bc49716dfbe3b5875296cde4477dc492cecd32; Libreria libfile_1afcef02e7bc819188f95d587d95019f. Il sottoinsieme remoto non contiene il bundle applicativo e non dimostra da solo il replay integrale.

Riesaminare COP-01 e COP-02 sul nuovo head esatto; indicare eventuali difetti residui e limiti. Distinguere Q1–Q5 non verificati da rilievi risolti. Nessuna ratifica, modifica a gate/workflow, esecuzione Actions, emissione, merge, spesa aggiuntiva o rilascio. E0 HOLD; #307/#326 invariati. Piano permanente: https://github.com/antoniocorsano-boop/registro-docente/issues/391#issuecomment-7463231559 .
