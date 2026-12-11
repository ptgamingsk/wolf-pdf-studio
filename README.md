# WOLF PDF Studio 1.1.5 – STARTUP PERFORMANCE FIX

Desktopový projekt pre Windows 11 x64. Vývojár **PTGamingSK – WOLF EDITION**.  
[Web PTGamingSK](https://ptgamingsk.github.io/)

## Spustenie zo zdrojového kódu

Vo Windows otvor PowerShell v koreňovom priečinku projektu. Použi 64-bitový Python 3.12 s Tcl/Tk.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

PDF môžeš otvoriť tlačidlom **Otvoriť PDF**, skratkou `Ctrl+O`, potiahnutím z Prieskumníka alebo zadaním cesty pri štarte. Predvolený jazyk je slovenčina. Češtinu, angličtinu a svetlý motív vyberieš v nastaveniach.

Pri úpravách vyber nástroj z ponuky **Úpravy** a klikni alebo ťahaj po strane. **Uložiť kópiu** vytvorí nový súbor. `Ctrl+Z` a `Ctrl+Y` prechádzajú posledných 12 stavov dokumentu. Pri kopírovaní textu sa kopíruje aktuálna strana. Kláves `F11` prepína celú obrazovku.

## Tlač PDF vo Windows

Otvor PDF a použi **Tlačiť** na paneli, **Súbor → Tlačiť** alebo **Ctrl+P**. V systémovom dialógu zvoľ tlačiareň, papier a orientáciu. Možnosti ovládača zahŕňajú farebný režim, ak ho tlačiareň podporuje. Po potvrdení sa otvorí náhľad so skutočnými rozmermi a tlačovou oblasťou vybranej tlačiarne.

V náhľade môžeš vybrať všetky strany, aktuálnu stranu alebo rozsah, nastaviť kópie, mierku a čiernobiely výstup. Kliknutím na **Tlačiť** odošleš strany priamo do Windows tlačového systému. Strany sa vykresľujú po jednej s rozlíšením do 300 DPI. Pri skutočnej veľkosti sa obsah mimo tlačovej oblasti oreže.

## Funkcie a hranice

| Oblasť | Rozsah |
| --- | --- |
| Čítačka | Karty, nedávne súbory, PDF záložky, náhľady po šiestich, približovanie, posun v rámci strany, vyhľadávanie v textovej vrstve a kopírovanie textu strany. Natívna Windows tlač s náhľadom aktuálneho dokumentu. |
| Úpravy | Text, obrázky, poznámky PDF, vyznačenie obdĺžnika, kreslenie, vodoznak strany, vizuálny podpis z JPG alebo PNG. Vizuálny podpis je grafika. Pri označení rotovanej strany s anotáciami aplikácia úpravu odmietne, aby nevznikol posun existujúcich anotácií. |
| Práca so stranami | Prázdne PDF, zlúčenie, rozdelenie po stranách, otáčanie, odstránenie, presun, export rozsahov a bezstratová kompresia obsahových streamov s odstránením duplicít. Úspora miesta závisí od zdrojového PDF. |
| Konverzia | JPG/PNG na PDF, aktuálna strana na PNG, PDF na TXT a textový DOCX. Word, Excel a PowerPoint na PDF používa lokálnu inštaláciu LibreOffice. Word export prenáša text a členenie na strany. |
| OCR | Sken alebo obrázok na prehľadávateľný PDF s rastrovými stranami a textovou vrstvou. Tesseract musí byť dostupný v `PATH`. Pre slovenčinu a češtinu potrebuješ `slk.traineddata` a `ces.traineddata`. Pre angličtinu potrebuješ `eng.traineddata`. Príkaz `tesseract --list-langs` vypíše dostupné jazyky. |
| Ochrana | AES-256 s heslom používateľa a samostatným heslom vlastníka. Nastavenia tlače, kopírovania a úprav. Odomknutú kópiu vytvára heslo vlastníka. Pri šifrovaných súboroch sa v aplikácii povoľuje prezeranie a operácie podľa oprávnení. Práva závisia aj od správania ďalších prehliadačov. |
| Aktualizácie | Kontrola pri spustení aj na vyžiadanie, verzia, história a stiahnutie overeného inštalátora. Kanál používa GitHub Releases a potrebuje údaje vydavateľa podľa postupu nižšie. |
| Diagnostika | Rotujúci log `%LOCALAPPDATA%\WOLF PDF Studio\wolf.log`. Portable ukladá log a nastavenia do `data` vedľa EXE. Dočasné pracovné kópie sa odstraňujú pri riadnom zatvorení. Pri páde môžu zostať v systémovom priečinku pre dočasné súbory. |
| Výkon | Vykresľuje sa aktuálna strana a náhľady po dávkach. Dlhší rozmer pracovného náhľadu je najviac 4 000 pixelov. Úpravy používajú diskové verzie. Hromadné operácie a OCR môžu počas spracovania blokovať okno a pri veľkých súboroch vyžadovať viac pamäte a voľného miesta. |

Základné PDF funkcie, konverzia nástrojmi nainštalovanými na počítači a OCR spracúvajú dokumenty lokálne. Na web sa pripája odkaz na stránku projektu a nakonfigurovaná kontrola aktualizácií.

### Pripravované

- Úprava existujúceho textu na mieste vyžaduje zachovanie pôvodných fontov, tvarovania a rozloženia. PDF jadro v tomto projekte používa vkladanie novej vrstvy.
- Súvislý režim viacerých strán s plynulými animáciami a výber jednotlivých slov myšou vyžadujú vlastnú virtualizovanú plochu a mapovanie textu na súradnice.
- Export celého PDF do sady obrázkov a verný prevod tabuliek, formulárov a grafiky do Wordu potrebujú samostatný konverzný modul.
- Pokročilé PDF závislosti pri úpravách, napríklad digitálne podpísané dokumenty, XFA, portfóliá a špecifické tlačové profily, potrebujú dodatočné testy. Prepis dokumentu môže zneplatniť existujúci kryptografický podpis.
- Rozhranie a ovládacie prvky sú v SK/CZ/EN. Podrobnosti chýb z knižníc a systémové dialógy sa zobrazujú v jazyku svojho zdroja.
- Tesseract s jazykmi `slk` a `ces`, LibreOffice konverzie, natívna tlač, Drag & Drop vo Windows a testovanie MSIX vyžadujú cieľový Windows s týmito závislosťami.

## Zostavenie pre Windows x64

GitHub Actions používa `.github/workflows/windows.yml`. Na získanie balíkov stačí GitHub. Na svojom počítači nepotrebuješ Python ani kompilátor.

1. Nahraj obsah priečinka `WOLF-PDF-Studio` do koreňa repozitára na jeho predvolenú vetvu. Nahraj aj skrytý priečinok `.github`. Po nahratí skontroluj, že `.github/workflows/windows.yml` a `app.py` ležia v tom istom koreňovom priečinku.
2. Otvor **Actions → WOLF PDF Studio Windows x64**. Ak sa build už spustil po nahratí súborov, otvor jeho beh. Inak stlač **Run workflow**.
3. Po úspešnom dokončení otvor výsledok behu a v sekcii **Artifacts** klikni na **WOLF-PDF-Studio-Windows-x64**. Rozbaľ stiahnutý ZIP.
4. Spusti `WOLF-PDF-Studio-Setup-x64.exe`. Setup pridá odkazy na pracovnú plochu aj do ponuky Štart. Odinštalovanie je v **Nastavenia → Aplikácie → Nainštalované aplikácie**. Prenosnú verziu použiješ rozbalením celého vnútorného archívu `WOLF-PDF-Studio-Portable-x64.zip` a spustením `WOLF-PDF-Studio.exe`.

Oba balíky obsahujú runtime Pythonu a PDF knižnice. Voliteľné OCR a Office konverzie naďalej využívajú samostatne nainštalovaný Tesseract a LibreOffice. Súbor `SHA256SUMS.txt` obsahuje odtlačky výsledných súborov. Štandardný CI build vytvára balíky bez Authenticode podpisu.

Pri lokálnom zostavení potrebuješ Python 3.12 x64 a Inno Setup 6.5 alebo novší.

```powershell
python -m pip install -r requirements.txt pyinstaller==6.17.0
.\packaging\build.ps1
```

Windows SDK potrebuješ pri voliteľnom balení `-IncludeMsix` alebo podpisovaní certifikátom z úložiska Windows cez `-SignThumbprint`. Workflow preveruje známe zraniteľnosti závislostí cez pip-audit pred balením.

Pre Microsoft Store doplň presné `Identity Name` a `Publisher` z Partner Center do `packaging/AppxManifest.xml`. Manifest používa oprávnenie `runFullTrust` pre desktopový program. Pri bočnej inštalácii MSIX potrebuje dôveryhodný podpis s identitou manifestu.

### GitHub Releases a WOLF Update

1. Pridaj `assets/update-source.txt` s jediným riadkom `vlastnik/repozitar` a `assets/update-public.pem` s verejným kľúčom Ed25519. Tieto súbory musia byť súčasťou buildu už pri distribúcii.
2. Sprav Windows x64 build a podpíš spustiteľné súbory. Verziu zosúlaď medzi `updates.py`, `packaging/setup.iss` a manifestom.
3. Vytvor text histórie. Vydavateľ lokálne spustí `python packaging/sign_release.py release 1.0.1 HISTORY.txt C:/sukromne/update-key.pem`. Súkromný kľúč drž mimo projektu a vydania.
4. Zverejni tag `v1.0.1`, inštalátor a súbory `wolf-update.json`, `wolf-update.sig`. Aplikácia overí podpis manifestu pripnutým kľúčom a stiahnutý inštalátor porovná so SHA-256 hodnotou z podpísaného manifestu. Inštalátor sa automaticky nespúšťa.

## Overenie

```powershell
python -m unittest discover -s tests -v
```

Výsledky vykonaného overenia sú v [TESTOVANIE.md](TESTOVANIE.md). Workflow obsahuje spustenie zabalenej aplikácie, tichú inštaláciu, druhé spustenie po inštalácii a odinštalovanie na Windows runneri. Úspešné zostavenie workflow je podmienkou na prevzatie balíkov.

## Licencie závislostí

Distribúcia používa pypdf (BSD-3-Clause), pypdfium2/PDFium (Apache-2.0, BSD-3-Clause a oznámenia tretích strán), ReportLab (BSD), Pillow (MIT-CMU), python-docx (MIT), cryptography (Apache-2.0 alebo BSD-3-Clause), Tcl/Tk a CPython. Prenos súborov do okna zabezpečuje tkinterdnd2 a nadväzujúce natívne knižnice. Zostavenie kopíruje dostupné licenčné súbory z nainštalovaných balíkov do `ThirdParty`. Písmo DejaVu má licenciu uloženú v `assets`. LibreOffice a Tesseract sú voliteľné samostatné inštalácie. Pred distribúciou skontroluj výsledný obsah `ThirdParty` pre konkrétne Windows binárky.

- [Licencia pypdf](https://pypi.org/project/pypdf/6.21.4/)
- [Licencie a podmienky pypdfium2](https://github.com/pypdfium2-team/pypdfium2#licensing)
- [Windows distribúcia a Microsoft Store](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/choose-distribution-path)

## Pracovný priestor 1.1.3

Panel dokumentu má samostatné náhľady strán, pravý panel nástrojov a ukazovateľ priblíženia. Ikona navigácie prepína medzi plnou šírkou, ikonami a skrytým panelom. Za deliacu čiaru rozbaleného panela sa dá potiahnuť. Ikony v hornom paneli samostatne prepínajú náhľady a nástroje. Režim prispôsobenia šírke reaguje na zmenu veľkosti okna. SVG symboly sú v `assets/tools.svg` a rasterizujú sa pre existujúci Tk/ttk.

PySide6 je technicky použiteľný, ale prechod by zasiahol prepojenie kariet, anotácií, klávesových skratiek, drag and drop, náhľadu tlače a balenia. Pre 1.1.3 zostáva Tk/ttk. Prípadná distribúcia PySide6 by vyžadovala skontrolovať licenciu každého použitého modulu. Pri LGPLv3 treba riešiť licenčné oznámenia, zdrojový kód zahrnutých knižníc a možnosť ich výmeny, alebo zvoliť vhodnú komerčnú licenciu. [Qt for Python](https://doc.qt.io/qtforpython-6/)


Novootvorené PDF sa zobrazí v režime **Celá strana** a hlavná navigácia sa skryje. Ikona vpravo hore ju znovu zobrazí. Spodná lišta ponúka režimy Celá strana, Prispôsobiť šírke a Skutočná veľkosť. Priblíženie možno meniť aj cez Ctrl + koliesko nad PDF. Aplikácia si pamätá panely náhľadov a nástrojov, šírku navigácie a jej posledné rozbalenie. Voľba mierky zostáva v otvorenej karte. Pri každom novom otvorení má prednosť zobrazenie celej strany.


## Profil štartu 1.1.5

Windows workflow meria čas od spustenia x64 EXE po prijatie prvého príkazu na zobrazenej domovskej obrazovke. Porovnanie používa samostatne zostavené, rovnako inštrumentované verzie 1.1.4 a 1.1.5, prázdne profily a rovnaký runner. Uvádza prvý beh každého EXE a medián piatich opakovaných štartov. Cache Windows sa nevyprázdňuje, takže prvý beh nie je štart bezprostredne po reštarte systému.

Katalóg PNG sa vytvára pri vývoji príkazom `python packaging/build_ui_assets.py` z pôvodného loga, farebných paliet a SVG. Obe farebné témy používajú tie isté pôvodné zdroje. Pillow a PDF jadro sa načítajú podľa potreby pri práci s dokumentom.
