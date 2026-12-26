# Reading papers and voice: test results

Measured on 24 and 25 December 2026 on a two-core processor without a graphics card. Repeat the page tests with `python tools/ocr_benchmark.py` and the handwriting test with `python tools/number_reader/evaluate.py`.

All pages are synthetic. The handwriting is real, written by hundreds of people for two public collections. **No real worker's ledger has been tested.**

## Typed ledgers with Western numerals (40,000)

Dates and amounts read exactly right:

| Page | PaddleOCR | Tesseract | EasyOCR | The app now |
|---|---|---|---|---|
| English | 15 of 15 | 15 of 15 | 6 of 15 | 15 of 15 |
| English, blurred and tilted | 15 of 15 | 15 of 15 | 3 of 15 | 15 of 15 |
| English, second ledger | 9 of 9 | 9 of 9 | 3 of 9 | 9 of 9 |
| English, handwriting-style font | 9 of 9 | 6 of 9 | 6 of 9 | 9 of 9 |
| Urdu, Naskh print | 12 of 12 | 11 of 12 | 12 of 12 | 12 of 12 |
| Urdu, Nastaliq print | 12 of 12 | 12 of 12 | 12 of 12 | 12 of 12 |
| Sindhi | 9 of 9 | 8 of 9 | not supported | 9 of 9 |
| Pashto | 6 of 6 | 6 of 6 | not supported | 6 of 6 |

## Letters and receipts, photographed with a phone

Eight printed pages (three in English, four in Urdu, one in Sindhi), each turned into four photos: good, slanted with a shadow, bent and dim, and taken sideways. The share of **whole words** read exactly right, before and after the change of 25 December:

| Pages | Good photo | Slanted, shadow | Bent, dim | Sideways |
|---|---|---|---|---|
| English | 100 → **100%** | 100 → **100%** | 54 → **100%** | 1 → **100%** |
| Urdu, Naskh print (2 pages) | 46 → **100%** | 44 → **100%** | 22 → **88%** | 0 → **100%** |
| Urdu, Nastaliq print (2 pages) | 4 → **50%** | 4 → **47%** | 4 → **48%** | 0 → **49%** |
| Sindhi | 38 → **100%** | 36 → **98%** | 29 → **98%** | 0 → **100%** |

What changed: the page is turned upright and made flat first, and printed Urdu, Sindhi and Pashto words are read with Tesseract's best models inside the app. **Nastaliq is still weak**: about 8 letters in 10, but only half of the whole words. Compare the text with the photo and correct it.

These are clean pages made on a computer and then photographed by a program. Real papers with stamps, folds and stains will be harder.

## Urdu and Sindhi numerals (۴۰٬۰۰۰ and ٤٠٬٠٠٠)

Many ledgers in Sindh use these. No ready-made engine reads them well, so a small number reader was trained for this project.

| Test | PaddleOCR | Tesseract | EasyOCR | The app now |
|---|---|---|---|---|
| Printed, 384 dates and amounts in two fonts kept out of training | 120 | 13 | 41 | **326** |
| Sample ledger in Urdu numerals | 0 of 15 | | | **15 of 15** |
| Sample ledger in Sindhi numerals | 0 of 12 | | | **11 of 12** |

## Real handwriting

Each test is 200 amounts, built from single digits by different writers. None of these digits were used in training. This is harder than one person's page in one way, and easier in another: there are no words, stains or crossed-out entries.

| Amounts read exactly right | PaddleOCR | Tesseract | EasyOCR | The app now |
|---|---|---|---|---|
| Urdu numerals | 5 of 200 | 0 of 200 | 1 of 200 | **170 of 200** |
| Western numerals | 148 of 200 | 22 of 200 | 63 of 200 | **173 of 200** |

About one handwritten amount in seven is still wrong, and a few of those look certain: 7 of the 143 Urdu amounts that were not marked as unclear were wrong. Handwritten words are in the next part.

## Handwritten Urdu words

Until 25 December handwritten words went to the reader of print, which cannot read them. Now a model made for handwritten Urdu reads them (CALText, University of the Punjab, trained on the writing of 100 people). Shadow and the ruled lines of the notebook are removed first, joined and split words are repaired with a list of 22,000 Urdu words, and handwriting is noticed even if nobody ticks "handwritten".

Test: seven real handwritten lines, typed by hand for comparison, on one page. **Seven lines are very few, and they are sample lines published with the model, so other handwriting can be read worse.**

| Page | Letters wrong | Words wrong |
|---|---|---|
| The reader used before | 72% | 93% |
| Plain paper | 9 to 11% | 24 to 28% |
| Ruled notebook paper | 13% | 29% |
| Slanted photo from a phone | 13% | 31 to 32% |

* About **one word in four to one in three is still wrong**. The text must be compared with the photo and corrected before it is used; the app says so and nothing read from a photo counts as a checked fact.
* A figure inside a line of handwriting is always marked "please look at this". If its value is not certain, the app writes "؟" and does not guess. Figures that stand alone, as in a ledger, are read by the number reader above.
* Only Urdu. Handwritten Sindhi and Pashto words are still read badly.
* About 10 seconds for a page.

## Phone-like photos

The ten demo pages, 114 dates and amounts, saved as photos with tilt, shadow, noise and blur:

| Photo | Read right | Wrong and not marked |
|---|---|---|
| Flat | 111 of 114 | 0 |
| Tilted, with shadow | 110 of 114 | 0 |
| Badly tilted, dark and blurred | 98 of 114 | 0 |

## Decision

PaddleOCR finds the lines and reads English words and Western numerals. Tesseract reads printed Urdu, Sindhi and Pashto words. The project's own reader reads Urdu and Sindhi numerals. It all runs on this computer, takes about 5 to 10 seconds a page, and needs nothing extra installed.

## How the app protects people from mistakes

- Every amount is read more than once. If the readings differ, the line says **Not clear**.
- The worker sees each line beside the photo and marks it right or not right, or types the line.
- Handwritten papers always go to a person.
- Balances are added up again, and gaps and missing pages are pointed out.
- Nothing read from a photo counts as verified until a staff member confirms it. The original photo never changes.

## Voice to text

Tested with **real people speaking Urdu**: 66 short recordings from television, interviews, news, video blogs and the street, published with their text by the authors of an Urdu speech corpus ([recordings](https://github.com/interspeech-urdu-demo/Urdu-corpus-demo)). Half of the first 48 were used to set the weights, the rest only to check. Lower is better.

| Recordings | Words wrong before | Words wrong now |
|---|---|---|
| 48 short ones in Urdu | 34% | **24%** |
| 14 more, half of them mixed with English | 36% | **34%** |
| 4 long conversations, one of them in Sindhi | not measured | 41% |
| Urdu spoken while the screen is set to English | about 100% (it came out as invented English) | **the same as above** |
| Computer voice, five sentences about this work | 12 of 53 | 8 of 53 |
| Computer voice in English, three sentences | 2 of 31 | 0 of 31 |
| Sindhi, Pashto | not measured | not measured. Expect more mistakes |

**Two things were wrong before.** First, the app trusted the language of the screen. Someone who spoke Urdu with "Speak in: English" got English sentences that nobody had said. Now the app listens which language it is: all 48 Urdu and all 7 English recordings were recognised. Second, one model alone misheard a lot. Now two listen: Omnilingual ASR hears the sounds, Whisper Turbo writes sentences, and a list of 22,000 Urdu words decides the spelling.

These recordings are hard: music, noise, fast speech. Clear speech close to the microphone does better. The recording is always kept, the worker checks the text, and nothing understood from it is used until they say it is right.

## Translation into English

NLLB-200 (600M) on this computer. It was read by eye on short sentences, not scored. Urdu came out well. Sindhi and Pashto had mistakes that change the meaning: a Sindhi sentence that can mean "was beaten" became "was killed". Large numbers such as دو لاکھ are written in digits first, because the model turned 200,000 into two million. After translating, the app compares the numbers and warns if one is missing.
