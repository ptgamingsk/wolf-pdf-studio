# Overenie WOLF PDF Studio 1.0.0

## Uskutočnené skúšky

V prostredí Linux x64 s Python 3.12 boli spustené integračné testy lokálneho PDF jadra. Vstupy tvoria generované PDF s diakritikou, textom a záložkami, generovaný sken, dokument s 500 stranami a externý viacstranový PDF dokument `lm-info.pdf` z balíka Latin Modern.

| Skúška | Výsledok |
| --- | --- |
| Otvorenie PDF, náhľad, extrakcia textu s diakritikou a čítanie záložky | Prešlo |
| Externý PDF: vykreslenie poslednej strany a vytvorenie samostatného PDF s vybranými stranami | Prešlo |
| Textová vrstva, poznámka, kresba, zvýraznenie, obrázok, vodoznak, grafický podpis a SHA-256 pôvodného dokumentu | Prešlo |
| Prázdny dokument, zlúčenie, presun, otáčanie, odstránenie, kompresia a export vybranej strany | Prešlo |
| AES-256, správne aj nesprávne heslo, obmedzenia a vytvorenie odomknutej kópie | Prešlo |
| JPG/PNG → PDF a textový PDF → DOCX | Prešlo |
| Tesseract OCR v angličtine z PNG aj z PDF | Prešlo |
| Vykreslenie poslednej strany v 500-stranovom dokumente | Prešlo |
| Overenie podpísaného aktualizačného manifestu a odmietnutie zmeneného manifestu | Prešlo |
| Syntaktická kontrola Pythonu a parsovanie manifestu XML a workflow YAML | Prešlo |

## Potrebné pred vydaním

- Windows build a skúška okna, kariet, histórie úprav, jazykov a motívu. Lokálny pokus o spustenie okna zablokoval nedostupný grafický displej. CI obsahuje smoke test, pričom výsledok z Windows runnera zatiaľ chýba.
- Windows workflow zostavuje Setup a Portable ZIP, kontroluje ciele odkazov na ploche a v ponuke Štart, spúšťa program z nainštalovanej aj rozbalenej prenosnej verzie a kontroluje odstránenie spustiteľného súboru a odkazov po odinštalovaní. Tieto kroky čakajú na prvý beh na Windows runneri. Podpísanie a voliteľná inštalácia MSIX sa overujú samostatne.
- Ručné testy Drag & Drop, tlače, vyhľadávania v okne, ukladania z GUI a prehľadávania medzi kartami.
- Konverzie Word/Excel/PowerPoint cez LibreOffice, OCR s jazykmi `slk` a `ces` a test na veľkých skenoch s meraním RAM, odozvy a stability.
- Nastavenie GitHub Releases, reálny test aktualizácie a kontrola konkrétneho súboru licenčných oznámení vo Windows distribúcii.
