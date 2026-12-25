# Models in this folder

| File | What it is | Licence |
|---|---|---|
| `ocr/detect.onnx`, `ocr/read_arabic.onnx`, `ocr/read_english.onnx` and the two `.txt` lists | PaddleOCR PP-OCRv5 mobile models by PaddlePaddle, in ONNX form from [ppu-paddle-ocr-models](https://github.com/PT-Perkasa-Pilar-Utama/ppu-paddle-ocr-models) | Apache 2.0 |
| `ocr/read_numbers.onnx` | Number reader for Urdu, Sindhi and Western numerals, trained for this project with `backend/tools/number_reader/train.py` | Uses the data below |
| `speech/silero_vad.onnx` | Silero voice activity detector: finds where someone is speaking | MIT |
| `speech/turbo-*` (downloaded by `python -m app.get_voice_model`) | Whisper Turbo by OpenAI, converted by the [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) project | MIT |
| `speech/sounds.int8.onnx`, `speech/sounds-tokens.txt` (downloaded) | Omnilingual ASR, 1 billion parameters, CTC version 2, by Meta, converted by sherpa-onnx | Apache 2.0 |
| `speech/urdu_words.txt` | 22,000 Urdu words with how common they are, from [wordfreq](https://github.com/rspeer/wordfreq) by Robyn Speer | Data under CC BY-SA 4.0 |
| `translate/*` (downloaded) | NLLB-200 distilled 600M by Meta, in the ONNX form made for [RTranslator](https://github.com/niedev/RTranslator) | **CC BY-NC 4.0: only for non-commercial use** |

**Training data of the number reader.** Handwritten Urdu digits from UHaT by Hazrat Ali and others, COMSATS University Islamabad ([record](https://zenodo.org/records/3670611), CC BY 4.0). Handwritten Western digits from MNIST. Printed numbers drawn with open fonts. No worker's record was used.
