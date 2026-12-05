# Experimente

## Alegerea modelului YOLO si a rezolutiei de analiza

**Clip de test:** intersectie din Shinjuku, Tokyo, filmata de sus, noaptea (1280x606, 30 FPS, 628 de cadre)
**Hardware:** AMD Ryzen 7 5825U, 16 GB RAM, fara placa video dedicata (rulare pe procesor)

| Model   | imgsz | Persoane/cadru | Masini/cadru | FPS mediu |
|---------|------:|---------------:|-------------:|----------:|
| yolo11n |   640 |            3,4 |          5,4 |      26,4 |
| yolo11n |  1280 |           19,4 |          8,9 |      12,4 |
| yolo11s |   640 |            7,3 |          5,5 |      16,9 |
| yolo11s |   960 |           21,7 |          6,1 |       9,2 |
| yolo11s |  1280 |           31,7 |          9,0 |       5,6 |
| yolo11m |   640 |           12,8 |          8,7 |       7,7 |

### Concluzii

- Rezolutia de analiza conteaza mai mult decat marimea modelului: la 640 px, persoanele mici devin prea mici ca sa fie recunoscute.
- Modelul `m` la 640 este si mai lent, si mai slab decat `n` la 1280.
- Am ales **yolo11n cu imgsz=1280**: este singura configuratie cu detectie buna care depaseste pragul de 10 FPS si lasa rezerva de viteza pentru tracking, drona virtuala si comunicatie.
- Decizia va fi reevaluata dupa implementarea dronei virtuale, unde obiectele vor aparea mai mari in imagine.

### Observatii

- Valorile reprezinta obiectele detectate de model, nu numarul real de obiecte din clip.
- Modelul `n` confunda uneori masinile indepartate cu motociclete.

## Reglarea trackerului ByteTrack

**Clip de test:** acelasi clip din Shinjuku (1280x606, 30 FPS, 628 de cadre)
**Configuratie detectie:** yolo11n, imgsz=1280, clase urmarite: persoana si masina

Am masurat cate ID-uri diferite apar pe ecran si care este cel mai mare ID atribuit de tracker. Diferenta dintre cele doua arata cate urmariri au fost pornite, dar nu s-au confirmat niciodata (ID-uri "pierdute").

| Configuratie                            | ID-uri afisate | ID maxim |
|-----------------------------------------|---------------:|---------:|
| implicita (buffer 30, new_track 0.25)   |            366 |     2557 |
| modificata (buffer 60, new_track 0.4)   |            196 |      276 |

Parametri modificati in `config/bytetrack_custom.yaml`:

- `new_track_thresh`: 0.25 -> 0.4 (increderea minima pentru a porni o urmarire noua)
- `track_buffer`: 30 -> 60 (cate cadre este pastrat un obiect pierdut, aprox. 2 secunde)

### Concluzii

- Cu setarile implicite, aproximativ 86% din ID-uri erau pierdute: detectii aparute intr-un singur cadru porneau urmariri care erau sterse imediat.
- Pragul mai mare pentru urmariri noi a eliminat aproape toate aceste urmariri false (ID-urile pierdute au scazut de la aprox. 2190 la 80).
- Memoria mai lunga permite obiectelor acoperite pentru scurt timp sa isi pastreze ID-ul, in loc sa primeasca unul nou la revenire.

### Dezavantaje

- Persoanele foarte greu de vazut (mici, slab luminate), pentru care modelul nu ajunge niciodata la increderea 0.4, nu mai sunt urmarite deloc. O parte din scaderea numarului de ID-uri afisate (de la 366 la 196) vine din acest efect, nu doar din pastrarea mai buna a ID-urilor.
- Cele doua efecte nu pot fi separate exact, deoarece numarul real de persoane din clip nu este cunoscut.
- O memorie mai lunga creste riscul ca, la revenirea unui obiect pierdut, ID-ul sa fie atribuit gresit altei persoane aflate in apropiere.

Pentru proiect, compromisul este acceptabil: scopul este urmarirea stabila a unei singure tinte vizibile, nu detectarea tuturor persoanelor din imagine.

## Comparatie YOLO11 si YOLO26

Aceeasi metoda de masurare ca la primul experiment, pe acelasi clip. Toate rularile din acest tabel au fost facute dupa actualizarea bibliotecii Ultralytics (necesara pentru YOLO26).

| Model   | imgsz | Persoane/cadru | Masini/cadru | FPS mediu |
|---------|------:|---------------:|-------------:|----------:|
| yolo11n |  1280 |           18,5 |          8,5 |      12,5 |
| yolo26n |   640 |            1,7 |          3,5 |      23,3 |
| yolo26n |   960 |            6,9 |          7,3 |      18,1 |
| yolo26n |  1280 |           16,2 |          7,8 |      12,3 |
| yolo26s |  1280 |           30,1 |         12,4 |       5,4 |

### Concluzii

- YOLO26 este mai nou (lansat in ianuarie 2026), iar producatorul il prezinta ca fiind mai rapid pe procesor si mai bun la obiecte mici. Pe clipul si pe laptopul folosite aici, aceste avantaje nu s-au confirmat.
- La varianta nano si rezolutia 1280, YOLO11 detecteaza putin mai multe persoane si masini decat YOLO26, la aceeasi viteza.
- Variantele "s" ale ambelor familii au detectie foarte buna, dar sunt prea lente (sub 6 FPS) pentru urmarirea in timp real.
- Raman la **yolo11n cu imgsz=1280**.

### Observatii

- Masuratorile producatorului au fost facute cu modelul exportat in format ONNX, pe alt hardware. Aici modelul ruleaza direct in PyTorch, pe un procesor AMD fara placa video dedicata.
- Clipul de test (noapte, persoane foarte mici) este un caz particular; rezultatele pot fi diferite pe alte tipuri de imagini, de exemplu pe filmari aeriene de zi.
- Numarul de detectii depinde de pragul de incredere folosit (implicit 0.25). Daca un model da in general scoruri de incredere mai mici, pierde mai multe detectii la acelasi prag.
- Reluarea testului cu yolo11n dupa actualizarea bibliotecii a dat valori cu cateva procente diferite fata de prima masurare (18,5 fata de 19,4 persoane/cadru). Diferentele mici dintre configuratii nu trebuie deci considerate semnificative.

## Alegerea automata a tintei (tip + marime)

Configuratie: tinta = persoana, regula = cea mai mare, asteptare = 60 de cadre.

| Indicator                 | Valoare    |
|---------------------------|-----------:|
| Cadre procesate           |        628 |
| Tinte alese               |          3 |
| Cadre cu tinta vizibila   | 417 (66%)  |

Evolutia increderii modelului pentru fiecare tinta, la alegere si in momentele in care a fost pierduta:

| Tinta | Increderea                                    |
|-------|-----------------------------------------------|
| 11    | 0.44 (alegere) -> 0.50 -> 0.28 -> 0.11        |
| 63    | 0.36 (alegere) -> 0.51 -> 0.27 -> 0.24 -> 0.10 |
| 146   | 0.65 (alegere) -> 0.32 -> 0.25 -> 0.14 -> 0.13 |

### Observatii

- Tinta isi pastreaza ID-ul dupa pierderi scurte (pana la 34 de cadre in test), datorita memoriei trackerului.
- Regula "cea mai mare" alege persoane din partea de jos a imaginii, deoarece acestea sunt cele mai apropiate de camera.
- Tinta este pierduta intermitent chiar daca persoana este vizibila integral in imagine. In 7 din 9 pierderi, increderea modelului scazuse treptat sub pragurile trackerului (ultimele valori: 0.10-0.32).
- Increderea scade pe masura ce persoana se apropie de coltul din stanga-jos. Cauza probabila: camera este montata sus, iar persoanele apropiate sunt vazute aproape de deasupra, diferit de imaginile pe care a fost antrenat modelul.
- In 2 din 9 pierderi tinta a disparut brusc, cu incredere buna (0.50-0.51). Cauza probabila este alta (de exemplu apropierea de alte persoane).
- Aceeasi persoana a primit doua ID-uri diferite (11 si 63): dupa 60 de cadre fara detectie, trackerul a renuntat la ID-ul vechi, iar la redetectare persoana a fost considerata un obiect nou. ByteTrack nu compara aspectul obiectelor, ci doar pozitia si marimea lor.

### Imbunatatiri planificate (M3)

- Regasirea tintei dupa pozitie, marime si culoare, pentru a recunoaste aceeasi persoana chiar daca trackerul i-a atribuit un ID nou.
- Evitarea alegerii tintelor aflate la marginea imaginii.
- Optional: testarea unui prag minim de incredere mai mic pentru tracker.

## Alegerea tintei prin click si analiza miscarii

### Alegerea prin click

| Mod de alegere        | Tinte alese | Cadre cu tinta vizibila |
|-----------------------|------------:|------------------------:|
| automat (cea mai mare)|           3 |               417 (66%) |
| manual (click)        |          11 |               504 (80%) |

- Prin click au fost alese persoane usor de vazut, cu incredere mare (0.86, 0.69, 0.61), in timp ce alegerea automata lua persoanele cele mai mari din partea de jos a imaginii, detectate mai slab.
- Un click poate rata daca persoana nu este detectata exact in acel moment (detectie intermitenta). Al doilea click, in acelasi loc, a selectat persoana corect.
- O persoana mica, aflata departe de camera (tinta 197, arie 364 px), a fost urmarita 151 de cadre fara nicio pierdere, in timp ce persoanele mari din partea de jos se pierdeau la fiecare 7-8 cadre. Acest lucru sustine ipoteza ca unghiul de sus afecteaza detectia persoanelor apropiate de camera.

### Analiza miscarii

- Viteza se calculeaza din pozitiile centrului tintei, in pixeli pe secunda, folosind numarul de cadre al clipului (30 FPS), nu viteza de procesare.
- Cu o fereastra de 10 pozitii, sageata de directie avea mici variatii de scurta durata, cauzate de modificarile chenarului (pozitia picioarelor, incredere mica). Cu 20 de pozitii, sageata este mai stabila, dar reactioneaza mai lent la schimbarile de directie. Am ales 20.
- Traseul este pastrat pentru fiecare obiect ales cel putin o data, inclusiv in perioadele in care nu este tinta curenta. La revenirea la o tinta anterioara, traseul este afisat complet.
- Limita: daca trackerul atribuie un ID nou aceleiasi persoane, istoricul porneste de la zero.

### Imbunatatiri planificate (M5)

- Incredere minima pentru alegerea automata a tintei (de exemplu 0.4), pentru a evita tintele detectate slab.

## Antrenare pe VisDrone: alegerea rezolutiei

Test de durata: o epoca pe 10% din imaginile de antrenare (647 imagini), model yolo26n, pe procesor, cu mosaic activ.

| imgsz | Antrenare (10%) | Epoca completa (estimare) | Epoci in 34 de ore |
|------:|----------------:|--------------------------:|-------------------:|
|   640 |            3:53 |                   ~40 min |                ~50 |
|   960 |           11:29 |                   ~2 ore  |                ~17 |

- La 960, antrenarea este de aproape 3 ori mai lenta decat la 640.
- Am ales 640 pentru antrenarea principala, pentru a avea suficiente epoci.
- Dupa o singura epoca, modelul antrenat la 960 gasea deja mai multi pietoni (recall 0.279 fata de 0.173 la 640), ceea ce confirma ca rezolutia mare ajuta la obiectele mici.
- Plan: antrenare principala la 640, urmata eventual de o rafinare scurta la 960, pornind de la modelul obtinut.

## Antrenare pe VisDrone

Model: yolo26n, pornind de la ponderile COCO (fine-tuning), antrenat pe VisDrone2019-DET (6471 imagini de antrenare, 548 de validare), la imgsz=640, pe procesor.

- Durata: 36 de epoci in 34 de ore (limita de timp), in medie aproximativ 57 de minute pe epoca.
- Rezultat pe setul de validare VisDrone: mAP50 = 0.324, mAP50-95 = 0.176.
- Pe clase: pieton mAP50 = 0.353, persoane (people) mAP50 = 0.269, masina mAP50 = 0.737.

Observatii despre antrenare:

- Pierderile pe setul de validare au scazut pana la final, deci modelul nu a memorat imaginile de antrenare (fara overfitting).
- Spre final, scorurile au crescut tot mai lent, in principal pentru ca rata de invatare a fost redusa aproape de zero pentru a incadra antrenarea in limita de timp. O antrenare suplimentara ar putea aduce imbunatatiri.
- Durata medie a unei epoci a fost mai mare decat cea estimata din testul scurt (57 fata de 40 de minute), probabil din cauza incalzirii procesorului la sarcina maxima timp de multe ore.

## Comparatie: modele COCO si modelul antrenat pe VisDrone

Test pe clipul din Shinjuku (628 de cadre). Pentru modelul VisDrone, persoanele includ clasele "pedestrian" si "people".

### Prag de incredere implicit (0.25)

| Model             | imgsz | Persoane/cadru | Masini/cadru | Incredere persoane | FPS  |
|-------------------|------:|---------------:|-------------:|-------------------:|-----:|
| yolo11n (COCO)    |  1280 |           18,5 |          8,5 |               0,39 | 12,9 |
| yolo26n (COCO)    |  1280 |           16,2 |          7,8 |               0,38 | 13,1 |
| yolo26n VisDrone  |   640 |           54,7 |          7,5 |               0,40 | 23,2 |
| yolo26n VisDrone  |   960 |           64,9 |         12,2 |               0,45 | 17,1 |
| yolo26n VisDrone  |  1280 |           71,8 |         11,9 |               0,46 | 12,5 |

### Prag de incredere 0.4 (doar detectiile sigure)

| Model             | imgsz | Persoane/cadru | Masini/cadru | Incredere persoane | FPS  |
|-------------------|------:|---------------:|-------------:|-------------------:|-----:|
| yolo11n (COCO)    |  1280 |            7,5 |          5,7 |               0,50 | 11,3 |
| yolo26n VisDrone  |   960 |           37,4 |          9,1 |               0,54 | 16,3 |

### Concluzii

- Modelul antrenat pe VisDrone detecteaza de aproximativ 3.5 ori mai multe persoane decat cel mai bun model COCO la pragul implicit si de 5 ori mai multe la pragul 0.4.
- Diferenta se pastreaza si la pragul 0.4, deci avantajul nu provine din detectii nesigure.
- Modelul VisDrone ruleaza mai repede (960 fata de 1280) si cu incredere medie mai mare.
- Antrenarea pe imagini filmate din drona rezolva problema observata anterior: persoanele vazute de sus erau detectate slab de modelele antrenate pe fotografii obisnuite.
- Configuratie aleasa: **yolo26n VisDrone, imgsz=960**.

### Greseli observate (model VisDrone antrenat la 640, rulat la imgsz=960)

- Detectie dubla: o persoana aflata la marginea cadrului, in stanga-jos, a fost detectata pentru scurt timp ca doua persoane (piciorul intr-un chenar separat).
- Fals pozitive statice: un stalp indepartat (stanga, sus) si un semafor (stanga, la mijloc) sunt detectate ca persoane. Obiectele verticale, subtiri si inchise la culoare, vazute de departe, seamana cu persoanele mici.
- Fals pozitive de scurta durata: o parte a unei masini (roata) care trecea pe langa semafor a fost detectata pentru scurt timp ca persoana.
- La pragul 0.4, cateva persoane reale nu au fost detectate o perioada de timp: pragul mai mare elimina si o parte din detectiile corecte, dar nesigure.
- Valorile din tabele reprezinta detectiile modelului, nu numarul real de persoane; precizia pe setul de validare este 0.45.

## Rafinare la 960

Modelul antrenat la 640 a fost antrenat in continuare la imgsz=960, pornind de la ponderile obtinute (fine-tuning in doua etape), pe procesor, cu o limita de 60 de ore.

### Desfasurarea rafinarii

- 32 de epoci in 60 de ore (prima epoca aproximativ 2.7 ore, restul aproximativ 1.9 ore fiecare).
- In primele epoci scorul a scazut usor (mAP50 de la 0.387 la 0.372 la epocile 4-6), deoarece rata de invatare a crescut la valoarea maxima dupa epocile de incalzire. Scorul a revenit si a depasit 0.40 incepand cu epoca 11.
- Pierderile pe validare au scazut pana la final (fara overfitting). La final, scorul inca crestea usor, dar rata de invatare era aproape de zero.

### Rezultate pe setul de validare VisDrone

Pentru a separa efectul rezolutiei de efectul antrenarii suplimentare, modelul antrenat la 640 a fost validat si la 960:

| Model                                          | Rezolutie validare | mAP50 total | mAP50 pieton | mAP50 people | mAP50 masina |
|------------------------------------------------|-------------------:|------------:|-------------:|-------------:|-------------:|
| Antrenat la 640 (34 h)                         |                640 |       0.324 |        0.353 |        0.269 |        0.737 |
| Antrenat la 640 (34 h)                         |                960 |       0.382 |        0.454 |        0.318 |        0.805 |
| Antrenat la 640 + rafinat la 960 (34 h + 60 h) |                960 |       0.432 |        0.504 |        0.387 |        0.824 |

Precizie / recall (rezultat total):

| Model                            | Rezolutie validare | Precizie | Recall | mAP50-95 |
|----------------------------------|-------------------:|---------:|-------:|---------:|
| Antrenat la 640                  |                640 |    0.451 |  0.337 |    0.176 |
| Antrenat la 640                  |                960 |    0.475 |  0.400 |    0.220 |
| Antrenat la 640 + rafinat la 960 |                960 |    0.525 |  0.431 |    0.250 |

Concluzii:

- Doar cresterea rezolutiei de validare (acelasi model) imbunatateste mAP50 total cu 0.058, iar pe cel al pietonilor cu 0.101: persoanele mici sunt vazute mult mai bine la rezolutie mare.
- Rafinarea la 960 adauga inca 0.050 la mAP50 total si la pietoni, respectiv 0.069 la clasa "people", comparativ cu modelul vechi validat la aceeasi rezolutie.
- Precizia creste de la 0.475 la 0.525, deci modelul rafinat face mai putine detectii gresite.
- Cele doua efecte (rezolutia si antrenarea suplimentara) au contributii comparabile pe total; la pietoni, rezolutia conteaza mai mult.

### Matricea de confuzie (observatii)

- Clasele "pedestrian" si "people" sunt des confundate intre ele. Pentru aplicatie confuzia nu conteaza, deoarece ambele sunt tratate ca persoana.
- Persoanele pe motocicleta sunt uneori detectate ca pietoni si invers, deoarece de sus arata asemanator.
- Masinile sunt confundate in principal cu dubele.
- Aproximativ 2000 de pietoni din setul de validare nu au fost detectati deloc.

### Test pe clipul din Shinjuku (imgsz=960)

| Model                         | Prag | Persoane/cadru | Masini/cadru | Incredere persoane | FPS  |
|-------------------------------|-----:|---------------:|-------------:|-------------------:|-----:|
| Antrenat la 640               | 0.25 |           64,9 |         12,2 |               0,45 | 17,1 |
| Antrenat la 640 + rafinat 960 | 0.25 |           66,4 |         11,5 |               0,48 | 17,0 |
| Antrenat la 640               | 0.4  |           37,4 |          9,1 |               0,54 | 16,3 |
| Antrenat la 640 + rafinat 960 | 0.4  |           42,7 |          9,1 |               0,56 | 17,7 |

- La pragul 0.25, numarul de persoane detectate este aproape acelasi, dar increderea medie creste. Probabil modelul rafinat face mai putine detectii false si gaseste mai multe persoane reale, iar cele doua efecte se compenseaza partial la numarare.
- La pragul 0.4, modelul rafinat detecteaza cu aproximativ 14% mai multe persoane sigure.
- Viteza este aceeasi (aceeasi arhitectura a modelului).
- Greselile observate anterior s-au redus: stalpul apropiat nu mai este detectat ca persoana; stalpul indepartat este inca detectat uneori, dar mai rar decat inainte; o parte din rotile unei masini este detectata ca persoana timp de 2-3 secunde, apoi detectia dispare.
- Modelul rafinat detecteaza si persoane foarte mici, aflate departe de camera, care nu erau detectate inainte.
- Configuratie aleasa pentru aplicatie: **yolo26n antrenat pe VisDrone la 640 si rafinat la 960, imgsz=960**.

## Comparatie vizuala: inainte si dupa antrenare

Script: `experiments/compare_models.py`. Ruleaza trei modele pe acelasi clip si salveaza un video cu imaginile una langa alta (`videos/comparatie_modele.mp4`), plus cadrele 100, 300 si 500 ca imagini (`docs/comparatie_cadru_*.jpg`). Prag de incredere: 0.4.

| Model                              | imgsz | Persoane/cadru |
|------------------------------------|------:|---------------:|
| yolo11n COCO (folosit inainte)     |  1280 |            7,5 |
| yolo26n COCO (inainte de antrenare)|  1280 |            6,0 |
| yolo26n VisDrone rafinat           |   960 |           42,7 |

- Diferenta dintre al doilea si al treilea model este doar antrenarea: acelasi model, inainte si dupa antrenarea pe VisDrone.
- Fara antrenare, yolo26n este putin mai slab decat yolo11n pe acest clip; dupa antrenare, detecteaza de aproximativ 7 ori mai multe persoane sigure decat inainte.

## Efectul modelului nou asupra urmaririi (alegere automata, fara click-uri)

Acelasi cod, aceeasi configuratie a trackerului, alegere automata (persoana cea mai mare), fara interventie manuala.

| Indicator                        | yolo11n COCO, 1280 | yolo26n VisDrone rafinat, 960 |
|----------------------------------|-------------------:|------------------------------:|
| Tinte alese                      |                  3 |                             4 |
| Pierderi ale tintei              |                 11 |                             4 |
| Cadre cu tinta vizibila          |          417 (66%) |                     446 (71%) |
| Increderea la alegerea tintei    |          0.36-0.65 |                     0.74-0.84 |
| Prima tinta, urmarire continua   |           9 cadre  |                    199 cadre  |

- Pierderile tintei au scazut de aproape 3 ori. Cu modelul vechi, tinta era pierduta la fiecare 7-8 cadre din cauza increderii mici; cu modelul nou este urmarita continuu zeci sau sute de cadre.
- Aproape toate pierderile ramase apar cand persoana iese din cadru (ultima incredere 0.11, centrul tintei la marginea de jos a imaginii). Regula "cea mai mare persoana" alege persoane aflate la marginea de jos, care parasesc imaginea in scurt timp.
- Procentul de cadre cu tinta vizibila creste mai putin (66% -> 71%), deoarece dupa fiecare iesire din cadru sistemul asteapta 60 de cadre inainte de a alege o tinta noua (aproximativ 180 de cadre in total).

### Problema observata la alegerea prin click

- La alegerea prin click a unor persoane mici, aflate in mijlocul imaginii, tinta este declarata pierduta desi persoana ramane detectata (chenarul nu dispare): trackerul ii atribuie un ID nou, iar traseul porneste de la zero.
- Cauza probabila: chenarele foarte mici (aproximativ 15x40 px) se suprapun putin intre cadre, iar trackerul (care leaga obiectele dupa suprapunerea chenarelor) nu mai recunoaste obiectul. Numarul mare de persoane detectate in jurul tintei creste riscul de confuzie.
- Solutii planificate: relaxarea pragului de potrivire al trackerului (match_thresh) si regasirea tintei dupa pozitie si marime.

## Imbunatatirea alegerii automate a tintei

Problema observata: regula "cea mai mare persoana" alegea persoane aflate la marginea de jos a imaginii (cele mai apropiate de camera), care paraseau cadrul in cateva secunde. Dupa fiecare iesire din cadru, sistemul astepta inca 60 de cadre inainte de a alege o tinta noua.

Modificari in `TargetSelector`:

- la alegerea automata sunt ignorate obiectele al caror chenar se afla la mai putin de 30 px de marginea imaginii;
- la alegerea automata sunt ignorate obiectele cu incredere sub 0.4;
- daca tinta dispare langa margine, asteptarea este redusa de la 60 la 10 cadre.

Alegerea prin click nu este afectata de aceste reguli.

Rezultate (alegere automata, fara click-uri, acelasi clip):

| Indicator               | Model vechi | Model nou | Model nou + alegere imbunatatita |
|-------------------------|------------:|----------:|---------------------------------:|
| Tinte alese             |           3 |         4 |                                3 |
| Pierderi ale tintei     |          11 |         4 |                                5 |
| Cadre cu tinta vizibila |   417 (66%) | 446 (71%) |                        604 (96%) |

- Procentul de cadre cu tinta vizibila a crescut de la 71% la 96%, in principal prin eliminarea asteptarii inutile dupa iesirea tintei din cadru.
- Numarul de pierderi a crescut usor (4 -> 5), dar pierderile ramase sunt foarte scurte (1-2 cadre), iar tinta este regasita imediat.
- Ultima tinta a fost urmarita din cadrul 313 pana la finalul clipului (peste 10 secunde).

## Drona virtuala cu control PID

Camera dronei este o fereastra de 640x303 decupata din scena (1280x606, fara benzile negre), care se deplaseaza peste scena. La fiecare cadru, un regulator PID (cate unul pe axa orizontala si pe cea verticala) primeste distanta dintre tinta si centrul imaginii dronei si calculeaza viteza dronei.

Parametri: Kp = 2.0, Ki = 0, Kd = 0.1, viteza maxima 300 px/s, zona moarta 8 px.

Simplificare: detectia si trackerul ruleaza pe scena completa, iar drona "vede" doar obiectele din fereastra ei. Daca trackerul ar rula pe imaginea in miscare a dronei, persoanele mici ar fi pierdute la fiecare deplasare a camerei. Simplificarea este echivalenta cu o compensare perfecta a miscarii camerei.

| Rulare                         | Tinte alese | Pierderi | Cadre cu tinta vizibila | Eroare medie de centrare |
|--------------------------------|------------:|---------:|------------------------:|-------------------------:|
| Alegere automata, fara click   |           4 |       17 |               400 (64%) |                    62 px |
| Cu alegere manuala (click-uri) |          14 |       19 |               531 (85%) |                   111 px |
| Alegere automata, Kp = 3.0     |           3 |       17 |               466 (74%) |                   140 px |

- Drona gaseste singura tinta si o urmareste, mentinand-o in medie la 62 px de centrul imaginii (alegere automata).
- Procentul de cadre cu tinta vizibila nu poate fi comparat cu rularile fara drona: drona vede doar o parte din scena, iar tinta poate fi aleasa doar dintre persoanele din imaginea dronei.
- Aproximativ 180 de cadre fara tinta provin din trei asteptari de cate 60 de cadre dupa pierderea tintei. Tintele au fost pierdute departe de marginea imaginii dronei, cu incredere mica (0.16-0.21), deci a fost aplicata asteptarea completa.
- La alegerea manuala, eroarea medie de centrare este mai mare, deoarece fiecare tinta noua este aleasa departe de centru, iar drona are nevoie de timp pentru a o aduce in centrul imaginii.
- Prin alegerea succesiva a unor tinte aflate in directia dorita, operatorul poate deplasa drona pe toata scena, chiar fara comenzi directe de pilotare.
- Drona urmareste tinta si cand aceasta alearga sau este aleasa intr-un colt al imaginii dronei: o aduce in centru fara sa ramana in urma.
- Rularea cu Kp = 3.0 a dat o eroare medie de centrare mai mare (140 px). Cauza probabila nu este regulatorul: ultima tinta se afla in coltul scenei, iar fereastra dronei ajunsese la marginea scenei si nu se mai putea deplasa, deci tinta a ramas departe de centru indiferent de Kp. In plus, dupa cadrul 164 au fost alese alte tinte decat in rularea cu Kp = 2.0, deci rularile nu sunt direct comparabile. Am pastrat Kp = 2.0.
- Limitare a metricii: eroarea medie de centrare include si momentele in care drona este blocata la marginea scenei.

## Comunicatia MQTT

Drona si statia de la sol folosesc doua conexiuni separate la brokerul Mosquitto. Imaginile trec direct (HTTP); restul datelor trec prin broker:

| Topic              | Sens                | Continut                                          |
|--------------------|---------------------|---------------------------------------------------|
| drona/telemetrie   | drona -> statie     | FPS, obiecte, tinta, miscarea tintei, eroarea de centrare, viteza dronei |
| drona/evenimente   | drona -> statie     | tinta noua, pierduta, regasita, abandonata, rezumat |
| drona/stare        | drona -> statie     | drona ruleaza sau este pe pauza                    |
| drona/comenzi      | statie -> drona     | start, pauza, reluare, alegerea tintei prin click  |

- Un program separat (`experiments/mqtt_monitor.py`) se aboneaza la `drona/#` si primeste toate mesajele, fara nicio modificare in drona sau in panou.
- Telemetria confirma explicatia pentru eroarea mare de centrare din colturile scenei: cand fereastra dronei ajunge la marginea scenei, viteza comandata de PID creste (de exemplu de la 119 la 180 px/s), dar eroarea creste si ea (de la 73 la 99 px), deoarece drona nu se mai poate deplasa.
- Comenzile operatorului (pauza, start, reluare, click) pleaca de la statia de la sol pe `drona/comenzi`, iar drona confirma imediat noua stare pe `drona/stare`.
- Exemplu de urmarire dupa alegerea prin click (tinta 412): eroarea de centrare scade in aproximativ 1.5 secunde de la 120 px la 41, 11 si 3 px, apoi drona se opreste.

## Controlul operatorului

Moduri de zbor: AUTO (drona urmareste tinta prin PID) si MANUAL (operatorul misca drona cu butoane sau sagetile tastaturii). Alte comenzi: zoom intre 0.6x si 2x (drona "urca" sau "coboara") si eliberarea tintei. Toate comenzile circula pe topicul `drona/comenzi`.

- La prima comanda de miscare, drona trece automat in modul MANUAL: operatorul preia controlul.
- Dupa eliberarea tintei, sistemul alege imediat o alta tinta si nu o mai alege automat pe cea eliberata.
- La zoom mare, tinta se poate pierde imediat: fereastra se micsoreaza in jurul centrului dronei, iar daca tinta nu era in centru (de exemplu in modul MANUAL), ramane in afara imaginii. In modul AUTO tinta este tinuta in centru, deci zoom-ul o pastreaza.
- Un pas de 20 px pe apasare s-a dovedit prea mare pentru un control fin; pasul a fost redus la 10 px.
- Zoom-ul a fost limitat la intervalul 1x-2x: 1x corespunde inaltimii maxime de zbor a dronei, deci operatorul poate doar sa se apropie de tinta (zoom pana la 2x), nu sa vada mai mult decat imaginea de la inaltimea maxima.

## Modul misiune (timp real)

In modul misiune, clipul este redat in timp real, ca imaginea unei camere: cadrele pe care procesarea nu le poate prinde sunt sarite. Nu exista pauza sau reluare.

| Rulare     | Durata | Cadre procesate      | Tinte alese | Pierderi | Cadre cu tinta vizibila |
|------------|-------:|---------------------:|------------:|---------:|------------------------:|
| Misiunea 1 |   21 s | 239 din 628 (389 sarite) |       5 |        5 |               114 (48%) |
| Misiunea 2 |   21 s | 243 din 628 (385 sarite) |       3 |        4 |               156 (64%) |

- Laptopul proceseaza aproximativ 11-12 cadre pe secunda, iar clipul are 30, deci aproximativ 60% din cadre sunt sarite.
- Tinta este pierduta mai des decat in modul test: intre doua cadre procesate trec 2-3 cadre din clip, persoanele se deplaseaza mai mult, iar trackerul (care leaga obiectele dupa suprapunerea chenarelor) le recunoaste mai greu. Modul test arata comportamentul ideal, modul misiune pe cel realist pentru hardware-ul folosit.
- La prima misiune, prima detectie a durat aproximativ 2.3 secunde (incalzirea modelului). Deoarece ceasul misiunii pornise deja, primele aproximativ 3 secunde din clip au fost sarite si tinta a fost pierduta imediat.
- Comenzile date intre doua misiuni sunt sterse la pornirea misiunii urmatoare, care incepe mereu in modul AUTO.