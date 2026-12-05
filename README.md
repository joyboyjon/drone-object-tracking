# Sistem de urmarire automata a unui obiect cu ajutorul unei drone

Proiect pentru materia **IoT & IOC**, Facultatea de Matematica si Informatica, Universitatea Transilvania din Brasov (Informatica ID, anul III).

Sistemul foloseste imaginea camerei unei drone pentru a detecta persoane si vehicule, alege o tinta (automat sau la indicatia unui operator), calculeaza cum se deplaseaza tinta si misca singur drona astfel incat tinta sa ramana in centrul imaginii. Datele si comenzile circula intre drona si statia de la sol prin protocolul MQTT, iar operatorul supravegheaza totul dintr-o pagina web.

Drona este simulata: camera ei este o fereastra care se deplaseaza peste o filmare realizata de sus.

## Functionalitati

- **Detectia obiectelor** cu YOLO26n, antrenat pe setul de date VisDrone (imagini filmate din drona).
- **Urmarirea obiectelor** intre cadre cu ByteTrack (fiecare obiect primeste un ID stabil).
- **Alegerea tintei** in doua moduri:
  - automat: cea mai mare persoana din imaginea dronei, cu incredere de cel putin 0.4, aflata departe de marginile imaginii;
  - manual: operatorul da click pe o persoana in pagina web.
- **Analiza miscarii tintei**: pozitie, viteza, directie si traseul parcurs.
- **Drona virtuala cu control PID**: drona isi ajusteaza singura pozitia ca tinta sa ramana in centrul imaginii.
- **Controlul operatorului**: mod AUTO (drona urmareste tinta) sau MANUAL (operatorul misca drona cu butoane sau cu sagetile tastaturii), zoom intre 1x si 2x, eliberarea tintei.
- **Comunicatie MQTT** intre drona si statia de la sol (telemetrie, evenimente, stare, comenzi).
- **Doua moduri de rulare**:
  - **test**: fiecare cadru este procesat; pauza si reluarea testului (rezultate repetabile);
  - **misiune**: imagine in timp real, ca de la o camera reala (cadrele care nu pot fi procesate la timp sunt sarite), fara pauza, cu un panou in stilul unei statii de control la sol.
- **Interfata operatorului (IOC)**: imaginea dronei, harta zonei, starea tintei si a dronei, jurnalul misiunii si comenzile operatorului.

## Arhitectura

```
                         +--------------------------------------------+
  Clip video (scena) --> |                 DRONA                       |
                         |  Detectie (YOLO26n VisDrone)                |
                         |      -> Urmarire (ByteTrack)                |
                         |      -> Alegerea tintei                     |
                         |      -> Analiza miscarii                    |
                         |      -> Control PID -> Drona virtuala       |
                         +--------------------------------------------+
                               |  telemetrie, evenimente, stare  ^
                               v                                  |  comenzi
                         +--------------------------------------------+
                         |         Broker MQTT (Mosquitto)            |
                         +--------------------------------------------+
                               |                                  ^
                               v                                  |
                         +--------------------------------------------+
                         |   STATIA DE LA SOL (server Flask + pagina)  |
                         |   imagini (HTTP), stare, jurnal, butoane    |
                         +--------------------------------------------+
                               ^
                               |  monitor MQTT separat (optional)
```

Topicuri MQTT:

| Topic              | Sens            | Continut                                                        |
|--------------------|-----------------|-----------------------------------------------------------------|
| `drona/telemetrie` | drona -> statie | FPS, obiecte, tinta, miscarea tintei, eroarea de centrare        |
| `drona/evenimente` | drona -> statie | tinta noua, pierduta, regasita, abandonata, rezumatul rularii    |
| `drona/stare`      | drona -> statie | drona ruleaza sau este pe pauza                                  |
| `drona/comenzi`    | statie -> drona | start, pauza, reluare, click pe tinta, mod AUTO/MANUAL, miscare manuala, zoom, eliberarea tintei |

Imaginile video nu trec prin MQTT (protocolul este gandit pentru mesaje mici), ci direct prin HTTP.

## Tehnologii

| Tehnologie            | Rol                                                         |
|-----------------------|-------------------------------------------------------------|
| Python 3.11           | limbajul proiectului                                         |
| Ultralytics YOLO26n   | detectia obiectelor (model antrenat pe VisDrone)             |
| ByteTrack             | urmarirea obiectelor intre cadre                             |
| OpenCV                | citirea clipului, decupaje, desenare                         |
| Regulator PID         | controlul miscarii dronei virtuale                           |
| MQTT, Mosquitto, paho-mqtt | comunicatia intre drona si statia de la sol             |
| Flask                 | serverul web al panoului de control                          |

## Instalare

1. Python 3.11 si un mediu virtual:

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. Brokerul MQTT **Mosquitto** (https://mosquitto.org/download/). Pe Windows se instaleaza ca serviciu si porneste automat pe portul 1883. Verificare: `Get-Service mosquitto` trebuie sa afiseze `Running`.

3. Modelul antrenat: se descarca `yolo26n_visdrone_960.pt` din sectiunea **Releases** a repository-ului si se pune in folderul `models/`.

4. Un clip video filmat de sus (camera fixa, inalta sau drona), pus in folderul `videos/`. Calea se seteaza in `VIDEO_PATH` din `main.py`. Clipul de test folosit nu este inclus in repository.

## Rulare

```powershell
python main.py
```

Se deschide in browser `http://127.0.0.1:5000` si se apasa **Start** (in modul misiune: **START MISIUNE**). Modul de rulare se alege din setarea `MODE` din `main.py` (`"test"` sau `"misiune"`).

Comenzile operatorului:

| Comanda          | Buton                 | Tasta     |
|------------------|-----------------------|-----------|
| Alegerea tintei  | click pe o persoana   | -         |
| Mod automat      | AUTO                  | A         |
| Mod manual       | MANUAL                | M         |
| Miscare manuala  | sagetile din pagina   | sagetile  |
| Zoom             | Zoom + / Zoom -       | + / -     |
| Eliberarea tintei| Elibereaza tinta      | E         |

Monitorul MQTT (optional, intr-un al doilea terminal) afiseaza toate mesajele dronei:

```powershell
python experiments/mqtt_monitor.py
```

Acelasi lucru se poate vedea si cu utilitarul inclus in Mosquitto:

```powershell
& "C:\Program Files\mosquitto\mosquitto_sub.exe" -t "drona/#" -v
```

Oprirea aplicatiei: `Ctrl+C` in terminal.

## Setari principale (`main.py`)

| Setare            | Valoare implicita                 | Rol                                                    |
|-------------------|-----------------------------------|--------------------------------------------------------|
| `MODE`            | `"test"`                          | modul de rulare: `"test"` sau `"misiune"`               |
| `MODEL_NAME`      | `models/yolo26n_visdrone_960.pt`  | modelul de detectie                                     |
| `IMG_SIZE`        | 960                               | rezolutia la care ruleaza modelul                       |
| `TARGET_CLASSES`  | `[0, 1]`                          | clasele acceptate ca tinta (pietoni si persoane)        |
| `MIN_TARGET_CONF` | 0.4                               | increderea minima la alegerea automata                  |
| `VIEW_SIZE`       | `(640, 303)`                      | marimea imaginii vazute de drona                        |
| `SCENE_BOUNDS`    | `(102, 0, 1178, 606)`             | zona utila a scenei (fara benzile negre ale clipului)   |
| `PID_KP`, `PID_KD`| 2.0, 0.1                          | parametrii regulatorului PID                            |
| `MAX_SPEED`       | 300                               | viteza maxima a dronei (px/s)                           |

## Structura proiectului

```
drone-object-tracking/
├── main.py                     # programul principal: drona + statia de la sol
├── requirements.txt
├── config/
│   └── bytetrack_custom.yaml   # configuratia trackerului
├── drone_tracker/
│   ├── video_source.py         # citirea clipului video
│   ├── tracks.py               # obiectele urmarite (Track)
│   ├── target_selector.py      # alegerea tintei (automat si prin click)
│   ├── motion.py               # viteza, directia si traseul tintei
│   ├── pid.py                  # regulatorul PID
│   ├── virtual_drone.py        # drona virtuala (fereastra peste scena)
│   ├── drawing.py              # desenarea pe imagini
│   ├── mqtt_link.py            # conexiunea MQTT
│   ├── web_server.py           # serverul web al statiei de la sol
│   └── templates/
│       ├── index.html          # panoul de control (modul test)
│       └── misiune.html        # panoul statiei de control (modul misiune)
├── experiments/
│   ├── test_yolo.py            # comparatia modelelor si rezolutiilor
│   ├── train_visdrone.py       # antrenarea pe VisDrone
│   ├── compare_models.py       # video de comparatie intre modele
│   └── mqtt_monitor.py         # monitor MQTT separat
└── docs/
    └── experimente.md          # toate masuratorile si observatiile
```

## Rezultate principale

Toate masuratorile sunt descrise in [docs/experimente.md](docs/experimente.md).

**Antrenarea pe VisDrone** (fine-tuning pornind de la YOLO26n, pe procesor, in doua etape: 34 h la 640, apoi 60 h la 960):

| Model                            | mAP50 (validare VisDrone) |
|----------------------------------|--------------------------:|
| Antrenat la 640                  |                     0.324 |
| Antrenat la 640 + rafinat la 960 |                     0.432 |

**Detectia pe clipul de test** (persoane detectate pe cadru, incredere de cel putin 0.4):

| Model                         | Persoane/cadru |
|-------------------------------|---------------:|
| yolo11n COCO (1280)           |            7.5 |
| yolo26n COCO (1280)           |            6.0 |
| yolo26n VisDrone rafinat (960)|           42.7 |

**Urmarirea tintei** (alegere automata, fara drona): tinta vizibila in 66% din cadre cu modelul initial si in 96% cu modelul antrenat si regula de alegere imbunatatita.

**Drona virtuala**: urmareste tinta fara oscilatii; dupa alegerea unei tinte, o aduce in centrul imaginii in aproximativ 1.5 secunde.

**Modul misiune**: laptopul proceseaza aproximativ 11-13 cadre pe secunda din cele 30 ale clipului, deci aproximativ 60% din cadre sunt sarite. Tinta este pierduta mai des decat in modul test, deoarece persoanele se deplaseaza mai mult intre doua cadre procesate.

## Limitari

- Drona este simulata; viteza si distantele sunt masurate in pixeli, nu in metri.
- Detectia si trackerul ruleaza pe scena completa, iar drona vede doar obiectele din fereastra ei (echivalent cu o compensare perfecta a miscarii camerei).
- Cand fereastra dronei ajunge la marginea scenei, tinta nu mai poate fi adusa in centru.
- La persoanele foarte mici, trackerul atribuie uneori un ID nou aceleiasi persoane, iar tinta este considerata pierduta.
- Modelul confunda uneori obiecte verticale indepartate (stalpi) cu persoane.
- In modul misiune, cadrele sarite fac urmarirea mai dificila (persoanele se deplaseaza mai mult intre doua cadre procesate).
- Sistemul a fost testat pe un singur clip, filmat noaptea, de la o camera fixa.

## Dezvoltari viitoare

- Regasirea tintei dupa pozitie, marime si culoare, cand trackerul ii atribuie un ID nou.
- Alegerea tintei dupa culoarea hainelor.
- Testarea pe filmari reale din drona si pe imagini de zi.
- Conectarea unei drone reale, prin aceeasi interfata ca drona virtuala.

## Jurnalul dezvoltarii

Cum a evoluat proiectul, ce probleme au aparut si cum au fost rezolvate. Detaliile masuratorilor sunt in [docs/experimente.md](docs/experimente.md).

1. **Alegerea abordarii.** Nu dispun de o drona fizica, asa ca am ales o drona simulata: camera ei este o fereastra care se misca peste o filmare facuta de sus. Restul sistemului comunica cu drona printr-o interfata comuna, astfel incat o drona reala ar putea fi conectata ulterior.

2. **Primul test de detectie.** Modelul YOLO cel mai mic (nano), la rezolutia implicita, detecta doar o mica parte din persoanele din clip. Am comparat mai multe modele si rezolutii pe laptop si am observat ca rezolutia de analiza conteaza mai mult decat marimea modelului. Am ales yolo11n la 1280, singura configuratie cu detectie buna peste 10 FPS.

3. **Urmarirea intre cadre.** Am adaugat ByteTrack, care da fiecarui obiect un ID stabil. Cu setarile implicite, majoritatea ID-urilor erau consumate de detectii aparute intr-un singur cadru. Prin reglarea trackerului, ID-ul maxim a scazut de la 2557 la 276.

4. **Alegerea automata a tintei.** Sistemul alegea cea mai mare persoana din imagine. Analizand jurnalul de evenimente, am observat ca tinta se pierdea des chiar daca persoana era vizibila: modelul era nesigur pe persoanele vazute de sus.

5. **Alegerea prin click si analiza miscarii.** Operatorul poate alege orice persoana printr-un click. Pentru tinta se calculeaza viteza, directia si traseul, iar traseul este pastrat pentru fiecare tinta aleasa anterior.

6. **Panoul de control web.** Imaginea, starea sistemului si jurnalul de evenimente au fost mutate intr-o pagina web, cu butoane pentru pornire, pauza si reluarea testului.

7. **Antrenarea pe VisDrone.** Pentru a rezolva detectia slaba a persoanelor vazute de sus, am antrenat modelul YOLO26n pe un set de date filmat din drona. Antrenarea a rulat pe procesor, in doua etape: 34 de ore la rezolutia 640 (rapid, multe treceri prin imagini), apoi 60 de ore la 960 (detaliile persoanelor mici). Scorul pe setul de validare a crescut de la 0.324 la 0.432, iar pe clipul de test modelul detecteaza de aproximativ 6 ori mai multe persoane sigure decat modelul initial.

8. **Imbunatatirea alegerii automate.** Cu modelul nou, tinta se pierdea mai rar, dar regula "cea mai mare persoana" alegea persoane de la marginea imaginii, care ieseau din cadru in cateva secunde. Am exclus tintele de langa margini si pe cele nesigure si am scurtat asteptarea dupa iesirea tintei din cadru. Tinta a ajuns sa fie urmarita in 96% din cadre, fata de 66% la inceput.

9. **Drona virtuala cu control PID.** Drona isi ajusteaza singura pozitia: un regulator PID transforma distanta dintre tinta si centrul imaginii in viteza de deplasare. Drona urmareste tinta fara oscilatii si o aduce in centru in aproximativ 1.5 secunde dupa alegere.

10. **Comunicatia MQTT.** Drona si statia de la sol au fost separate: comunica doar prin brokerul Mosquitto, pe patru topicuri (telemetrie, evenimente, stare, comenzi). Un program separat de monitorizare, precum si utilitarul `mosquitto_sub`, pot primi toate datele dronei fara nicio modificare in sistem.

11. **Controlul operatorului.** Operatorul poate prelua oricand controlul: modul MANUAL (miscare cu butoane sau sageti), zoom si eliberarea tintei. La prima comanda de miscare, drona trece singura in modul manual. Zoom-ul a fost limitat la 1x-2x, 1x fiind inaltimea maxima de zbor.

12. **Modul misiune.** Am adaugat un mod in timp real, ca de la o camera reala, cu un panou in stilul unei statii de control la sol. Prima detectie a modelului dura aproximativ 2 secunde si facea ca primele secunde ale misiunii sa fie sarite; problema a fost rezolvata printr-o detectie de "incalzire" inainte de pornirea ceasului misiunii.