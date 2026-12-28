"""Le fonti scientifiche dell'assistente per la salute.

Ogni scheda è stata controllata il 28 dicembre 2026 sulla pagina dell'articolo o sul suo riassunto (campo `letto`).
Regola: qui entra solo ciò che si è letto. Niente numeri a memoria.
`solidita` riguarda la conclusione usata nell'app, non il valore dell'articolo:
consolidata = raccomandazione di linee guida o consensus; moderata = più studi concordi, con limiti seri;
preliminare = indizi da confermare.
"""

SOLIDITA = {
    "consolidata": "Raccomandazione di linee guida o di società scientifiche. Non vuol dire effetto certo per ogni persona.",
    "moderata": "Più studi vanno nella stessa direzione, ma con limiti importanti: spesso osservano senza dimostrare la causa.",
    "preliminare": "Indizi interessanti ma ancora incerti: vale la pena provare, senza aspettarsi garanzie.",
}


def _f(autori, anno, titolo, dove, tipo, url, risultato, solidita, limiti, letto="testo"):
    return {"autori": autori, "anno": anno, "titolo": titolo, "dove": dove, "tipo": tipo, "url": url, "risultato": risultato,
            "solidita": solidita, "limiti": limiti, "letto": letto}


FONTI = {
    "oms2020": _f(
        "Bull FC, Al-Ansari SS, Biddle S e altri", 2020, "World Health Organization 2020 guidelines on physical activity and sedentary behaviour",
        "British Journal of Sports Medicine 54(24)", "Linee guida OMS", "https://doi.org/10.1136/bjsports-2020-102955",
        "Per gli adulti: 150–300 minuti a settimana di attività moderata, oppure 75–150 di attività vigorosa, o una combinazione; esercizi di forza almeno 2 giorni a settimana; meno tempo in sedentarietà, sostituendolo con movimento di qualsiasi intensità.",
        "consolidata", "Non esiste una soglia precisa di ore a sedere: le prove non bastavano per fissarla."),
    "acsm2026": _f(
        "Currier BS, D'Souza AC, Fiatarone Singh MA e altri", 2026, "American College of Sports Medicine Position Stand. Resistance Training Prescription for Muscle Function, Hypertrophy, and Physical Performance in Healthy Adults: An Overview of Reviews",
        "Medicine & Science in Sports & Exercise 58(4)", "Position stand ACSM", "https://doi.org/10.1249/MSS.0000000000003897",
        "137 revisioni sistematiche, oltre 30.000 adulti sani: rispetto a non fare esercizio, la forza migliora muscoli, potenza, equilibrio, velocità del cammino e altre capacità fisiche. Per la forza servono almeno 2 sedute a settimana.",
        "consolidata", "Qualità molto variabile delle revisioni incluse. Riguarda le capacità fisiche, non le malattie.", "riassunto"),
    "momma2022": _f(
        "Momma H, Kawakami R, Honda T, Sawada SS", 2022, "Muscle-strengthening activities are associated with lower risk and mortality in major non-communicable diseases: a systematic review and meta-analysis of cohort studies",
        "British Journal of Sports Medicine 56(13)", "Revisione sistematica e meta-analisi", "https://doi.org/10.1136/bjsports-2021-105061",
        "16 studi: chi fa esercizi di forza ha un rischio di morte per ogni causa più basso di circa il 15%. Il massimo si vede intorno a 30–60 minuti a settimana.",
        "moderata", "Gli autori giudicano la certezza per lo più «molto bassa»: studi osservazionali, allenamento riferito a voce, quasi tutti dagli Stati Uniti."),
    "ding2025": _f(
        "Ding M e altri", 2025, "Daily steps and health outcomes in adults: a systematic review and dose-response meta-analysis",
        "The Lancet Public Health", "Revisione sistematica e meta-analisi", "https://doi.org/10.1016/S2468-2667(25)00164-1",
        "57 studi: rispetto a 2.000 passi al giorno, circa 7.000 si associano a un rischio di morte più basso di circa il 47%. Anche piccoli aumenti contano; oltre 7.000 molti benefici crescono poco.",
        "moderata", "Studi osservazionali: chi sta già male cammina meno. Alcuni esiti si basano su pochi studi.", "comunicato e nota dell'università"),
    "ferguson2022": _f(
        "Ferguson T e altri", 2022, "Effectiveness of wearable activity trackers to increase physical activity and improve health: a systematic review of systematic reviews and meta-analyses",
        "The Lancet Digital Health", "Revisione di revisioni", "https://doi.org/10.1016/S2589-7500(22)00111-X",
        "Quasi 400 studi: tenere d'occhio il movimento con un dispositivo porta in media a circa 1.800 passi in più al giorno.",
        "moderata", "È una media: la risposta cambia molto da persona a persona e può calare nel tempo.", "resoconto"),
    "khurshid2023": _f(
        "Khurshid S, Al-Alusi MA, Churchill TW e altri", 2023, "Accelerometer-Derived \"Weekend Warrior\" Physical Activity and Incident Cardiovascular Disease",
        "JAMA 330(3)", "Studio osservazionale, 89.573 persone", "https://doi.org/10.1001/jama.2023.10875",
        "A parità di minuti, concentrare l'attività in uno o due giorni si associa a un rischio cardiovascolare simile a quello di chi la distribuisce.",
        "moderata", "Movimento misurato per una sola settimana, in una popolazione inglese per lo più bianca."),
    "buffey2022": _f(
        "Buffey AJ, Herring MP, Langley CK, Donnelly AE, Carson BP", 2022, "The Acute Effects of Interrupting Prolonged Sitting Time in Adults with Standing and Light-Intensity Walking on Biomarkers of Cardiometabolic Health in Adults: A Systematic Review and Meta-analysis",
        "Sports Medicine 52(8)", "Revisione sistematica e meta-analisi", "https://doi.org/10.1007/s40279-022-01649-4",
        "7 studi: interrompere il tempo a sedere camminando piano abbassa glicemia e insulina dopo i pasti più che alzarsi soltanto.",
        "preliminare", "Prove di un solo giorno in laboratorio, risultati molto diversi tra gli studi, effetti più deboli nei gruppi di sole donne. Non dimostra benefici a lungo termine."),
    "watson2015": _f(
        "Watson NF, Badr MS, Belenky G e altri", 2015, "Recommended Amount of Sleep for a Healthy Adult: A Joint Consensus Statement of the American Academy of Sleep Medicine and Sleep Research Society",
        "Sleep 38(6)", "Consensus di società scientifiche", "https://doi.org/10.5665/sleep.4716",
        "Tra 18 e 60 anni: 7 o più ore di sonno a notte, con regolarità. Dormire abitualmente meno si associa a peso, diabete, pressione alta, problemi cardiaci, depressione e più errori.",
        "consolidata", "Il bisogno di sonno cambia da persona a persona. Le prove sulle malattie sono soprattutto osservazionali."),
    "nsf2023": _f(
        "National Sleep Foundation, gruppo su orari e variabilità del sonno", 2023, "The importance of sleep regularity: a consensus statement of the National Sleep Foundation sleep timing and variability panel",
        "Sleep Health 9(6)", "Consensus di esperti, 63 studi", "https://doi.org/10.1016/j.sleh.2023.07.016",
        "Addormentarsi e svegliarsi a orari costanti è importante per salute, sicurezza e rendimento. Se in settimana si dorme poco, recuperare un po' nei giorni liberi può comunque aiutare.",
        "consolidata", "È un accordo tra esperti: non fissa una soglia oltre la quale l'irregolarità fa male.", "riassunto"),
    "windred2024": _f(
        "Windred DP, Burns AC, Lane JM e altri", 2024, "Sleep regularity is a stronger predictor of mortality risk than sleep duration: A prospective cohort study",
        "Sleep 47(1)", "Studio osservazionale, quasi 61.000 persone", "https://doi.org/10.1093/sleep/zsad253",
        "Chi aveva il sonno più regolare mostrava un rischio di morte più basso del 20–48% rispetto al gruppo più irregolare. La regolarità prevedeva il rischio meglio della durata.",
        "moderata", "Una sola settimana di misure, età media 63 anni, 97% di persone bianche. È un'associazione: non dimostra la causa."),
    "baron2021": _f(
        "Baron KG, Duffecy J, Reutrakul S e altri", 2021, "Behavioral interventions to extend sleep duration: A systematic review and meta-analysis",
        "Sleep Medicine Reviews 60", "Revisione sistematica e meta-analisi", "https://doi.org/10.1016/j.smrv.2021.101532",
        "42 studi: cambiare le abitudini può allungare il sonno. Funziona meglio fissare orari precisi che ricevere consigli generici.",
        "moderata", "Risultati molto diversi tra gli studi; molti riguardano ragazzi e studenti.", "riassunto"),
    "stutz2019": _f(
        "Stutz J, Eiholzer R, Spengler CM", 2019, "Effects of Evening Exercise on Sleep in Healthy Participants: A Systematic Review and Meta-Analysis",
        "Sports Medicine 49(2)", "Revisione sistematica e meta-analisi", "https://doi.org/10.1007/s40279-018-1015-0",
        "23 studi: allenarsi di sera, in generale, non peggiora il sonno. Potrebbe farlo l'attività vigorosa che finisce un'ora o meno prima di dormire.",
        "preliminare", "La parte sull'ultima ora è una possibilità indicata dagli autori: i risultati sull'intensità dipendono da un solo studio.", "riassunto"),
    "caffeina2023": _f(
        "Gardiner C e altri", 2023, "The effect of caffeine on subsequent sleep: A systematic review and meta-analysis",
        "Sleep Medicine Reviews", "Revisione sistematica e meta-analisi", "https://doi.org/10.1016/j.smrv.2023.101764",
        "24 studi: la caffeina toglie in media 45 minuti di sonno. Per evitarlo, l'ultimo caffè (circa 107 mg) andrebbe bevuto almeno 8,8 ore prima di dormire.",
        "moderata", "La sensibilità alla caffeina varia molto. Un espresso ne contiene di solito meno della tazza usata per il calcolo.", "riassunto"),
    "alcol2025": _f(
        "Gardiner C, Weakley J, Burke LM e altri", 2025, "The effect of alcohol on subsequent sleep in healthy adults: a systematic review and meta-analysis",
        "Sleep Medicine Reviews 80", "Revisione sistematica e meta-analisi", "https://research.monash.edu/en/publications/the-effect-of-alcohol-on-subsequent-sleep-in-healthy-adults-a-sys/",
        "27 studi: già circa due bicchieri ritardano e accorciano il sonno REM; con dosi maggiori l'effetto cresce.",
        "moderata", "Gli effetti sulla durata totale del sonno e sui risvegli restano incerti.", "riassunto"),
    "burns2021": _f(
        "Burns AC, Saxena R, Vetter C e altri", 2021, "Time spent in outdoor light is associated with mood, sleep, and circadian rhythm-related outcomes",
        "Journal of Affective Disorders 295", "Studio osservazionale, oltre 400.000 persone", "https://doi.org/10.1016/j.jad.2021.08.056",
        "Più tempo alla luce del giorno si associa a umore migliore, meno stanchezza e risveglio più facile.",
        "preliminare", "Luce, umore e sonno erano riferiti a voce. Negli anni successivi il legame resta, ma è molto piccolo. Età 37–73 anni."),
    "brown2022": _f(
        "Brown TM, Brainard GC, Cajochen C e altri", 2022, "Recommendations for daytime, evening, and nighttime indoor light exposure to best support physiology, sleep, and wakefulness in healthy adults",
        "PLoS Biology 20(3)", "Raccomandazioni di esperti", "https://doi.org/10.1371/journal.pbio.3001571",
        "Molta luce di giorno, meglio se naturale; luce bassa nelle 3 ore prima di dormire; buio durante il sonno.",
        "moderata", "Valori medi per adulti sani tra 18 e 55 anni: la sensibilità alla luce varia molto. L'orologio non misura la luce."),
    "fincham2023": _f(
        "Fincham GW, Strauss C, Montero-Marin J, Cavanagh K", 2023, "Effect of breathwork on stress and mental health: A meta-analysis of randomised-controlled trials",
        "Scientific Reports 13", "Meta-analisi di studi randomizzati", "https://doi.org/10.1038/s41598-022-27247-y",
        "12 studi, 785 persone: gli esercizi di respirazione riducono lo stress percepito, con un effetto da piccolo a medio.",
        "preliminare", "Rischio di distorsione moderato in gran parte degli studi; lo stress era riferito a voce, non misurato."),
    "meeusen2013": _f(
        "Meeusen R, Duclos M, Foster C e altri", 2013, "Prevention, diagnosis and treatment of the overtraining syndrome: Joint consensus statement of the ECSS and the ACSM",
        "European Journal of Sport Science 13(1)", "Consensus di società scientifiche", "https://doi.org/10.1080/17461391.2012.730061",
        "Il carico va bilanciato con il recupero. Nessuna misura da sola, HRV compresa, basta per riconoscere un eccesso di allenamento.",
        "consolidata", "Il quadro si valuta con un professionista, escludendo altre cause. L'app non può farlo.", "riassunto"),
    "buchheit2014": _f(
        "Buchheit M", 2014, "Monitoring training status with HR measures: do all roads lead to Rome?",
        "Frontiers in Physiology 5", "Rassegna metodologica", "https://doi.org/10.3389/fphys.2014.00073",
        "La HRV cambia naturalmente di circa il 10–20% da un giorno all'altro: vanno guardate le medie di più giorni, non il singolo valore.",
        "moderata", "Parla soprattutto di atleti e di misure fatte con strumenti diversi dall'orologio."),
    "zhang2016": _f(
        "Zhang D, Shen X, Qi X", 2016, "Resting heart rate and all-cause and cardiovascular mortality in the general population: a meta-analysis",
        "CMAJ 188(3)", "Revisione sistematica e meta-analisi", "https://doi.org/10.1503/cmaj.150535",
        "46 studi: ogni 10 battiti in più a riposo si associano a un rischio di morte più alto di circa il 9% (4% dopo la correzione statistica).",
        "moderata", "Associazione, non causa: il battito dipende da farmaci, forma fisica, salute generale e molto altro."),
    "singh2024": _f(
        "Singh B, Murphy A, Maher C, Smith AE", 2024, "Time to Form a Habit: A Systematic Review and Meta-Analysis of Health Behaviour Habit Formation and Its Determinants",
        "Healthcare 12(23)", "Revisione sistematica e meta-analisi", "https://doi.org/10.3390/healthcare12232488",
        "Perché un'abitudine diventi automatica servono di solito circa 2 mesi (mediana 59–66 giorni), con differenze enormi: da 4 a 335 giorni. Aiutano la mattina e la scelta personale.",
        "moderata", "Solo 4 studi hanno misurato davvero i giorni; più di metà ha un alto rischio di distorsione."),
    "doherty2024": _f(
        "Doherty C, Baldwin M, Keogh A, Caulfield B, Argent R", 2024, "Keeping Pace with Wearables: A Living Umbrella Review of Systematic Reviews Evaluating the Accuracy of Consumer Wearable Technologies in Health Measurement",
        "Sports Medicine 54(11)", "Revisione di revisioni", "https://doi.org/10.1007/s40279-024-02077-2",
        "Dispositivi da polso: battito con errore di circa ±3%; HRV buona a riposo; passi spesso contati per difetto; sonno spesso sovrastimato, anche oltre il 10%; calorie poco affidabili.",
        "moderata", "Mescola marche e modelli diversi: per il tuo orologio gli errori possono essere altri."),
    "schyvens2024": _f(
        "Schyvens AM, Van Oost NC, Aerts JM e altri", 2024, "Accuracy of Fitbit Charge 4, Garmin Vivosmart 4, and WHOOP Versus Polysomnography: Systematic Review",
        "JMIR mHealth and uHealth 12", "Revisione sistematica", "https://doi.org/10.2196/52192",
        "Un Garmin Vivosmart 4 sovrastimava il sonno in media di 47 minuti e distingueva male le fasi e i momenti di veglia.",
        "preliminare", "Due soli studi, 23 persone in tutto, su un modello non recente."),
    "siepe2025": _f(
        "Siepe BS e altri", 2025, "Associations between ecological momentary assessment and passive sensor data in a large student sample",
        "Journal of Psychopathology and Clinical Science", "Studio su circa 800 persone, 3 mesi", "https://doi.org/10.1037/abn0001013",
        "Il livello di «stress» del Garmin corrisponde pochissimo a quanto le persone dicono di sentirsi sotto stress. Per il sonno la corrispondenza è migliore.",
        "moderata", "Studenti con un solo modello di orologio. L'indice misura l'attivazione del corpo: anche entusiasmo, caffè o digestione lo alzano.", "resoconto dell'università"),
}
