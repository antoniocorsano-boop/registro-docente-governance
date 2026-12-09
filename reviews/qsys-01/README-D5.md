# RD-QSYS-01D5 — delta diagnostico di sola revisione

Baseline D4: a5dfa7aa001aac8f97baff487a18c10adc9e9197. PR #12 resta congelata sul D4 e conserva il rapporto Sourcery https://github.com/antoniocorsano-boop/registro-docente-governance/pull/12#pullrequestreview-6213222672 . Le note D2/D3/D4 sono storiche. Quattro sorgenti coincidono con il fascicolo D5 qualificato.

SR-01/04: motivo HOLD uniforme per autorità non leggibile o malformata; il percorso composto già respingeva il JSON invalido. SR-02/03: digest del rapporto statico integrale, rigenerato dagli oggetti Git originali e dal pilot AST TypeScript 5.8.3, SHA-256 cf0f60b99779f38ae7944da7d3038dcad2d8c7851460d98991f853c02977eecb. Il rapporto contiene percorsi e relazioni, non hash di snapshot per file; le istantanee effettive provengono da Git. Nessuna prova di chiusura runtime o esterna. SR-05: matrice del proponente sotto; SR-06: argv strutturato, shell=False esplicito, selettori di test validati; avviso statico non equivale a vulnerabilità dimostrata. Input del banco fidati, mai esecuzione di sorgenti non fidati.

Evidenze locali conservate: RED 12 fallimenti + 1 errore, GREEN 151/151 metodi unici, 4/4 mutazioni D3, rapporto rigenerato identico e impronte sorgenti/Git preservate. Fascicolo D5-DELTA SHA-256 08b474f914ee56310ddc12c93d30a20e30e80709c29bd50c53ac0e4a9f0b4922, Libreria libfile_8f3f39e7fecc8191905208458235b138, 14/14 voci manifesto, log replay incluso SHA-256 4e53018945e66a2172c96995ce0b68ae1302622093c263afa2285a61091ac91e. Replay riutilizza D3 cedfdc309b48b74a8ec4a63090bc49716dfbe3b5875296cde4477dc492cecd32 e D4 delta 7103a5bb399e73cdc9b24729b13f7de5c410ef34c5a6a24701660434d5284882. Non attribuire al revisore remoto il replay completo.

## Matrice motivata del proponente — non giudizio terzo

| Q | Stato | Motivazione e limite |
|---|---|---|
| Q1 | HOLD indipendente; positivo diagnostico | V6 immutato, laboratorio non emissivo; separazione e riuso da valutare indipendentemente. |
| Q2 | HOLD | Catena sintetica qualificata; contratto rebase/merge e autorità reale non provati. |
| Q3 | HOLD | Fixture non autenticate; contesto protetto, provenienza, completezza, rilettura e revoca operative da qualificare. |
| Q4 | HOLD | Rapporto statico rigenerato e vincolato; chiusura transitiva completa ignota, quindi niente riuso automatico. |
| Q5 | HOLD | Equivalenza e adozione non autorizzate; manca giudizio indipendente analitico. |

Riesame mirato dei sette rilievi CodeRabbit D3 e sei segnalazioni Sourcery D4, distinguendo difetti, duplicati e limiti. Nessun nuovo PASS ufficiale, nessuna emissione, merge, spesa, modifica gate/workflow o rilascio. #307/#326 e condizioni R1/R2/G/SCA/R3 invariati. Piano permanente https://github.com/antoniocorsano-boop/registro-docente/issues/391#issuecomment-7465099871 .
