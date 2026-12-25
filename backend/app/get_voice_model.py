"""Downloads the models that turn speech into text and Urdu, Sindhi and Pashto into English. Each is fetched once, checked, and then works without internet.

    python -m app.get_voice_model              everything that is still missing (2.4 GB)
    python -m app.get_voice_model voice        only voice to text (1.4 GB)
    python -m app.get_voice_model translate    only the English translation (1 GB)

Sources and licences are listed in models/NOTICE.md. Without these files the app still works: recordings and foreign words are kept for a person.
"""
import hashlib
import logging
import sys
import tarfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import IO

from .config import get_settings

SPEECH = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
NLLB = "https://github.com/niedev/RTranslator/releases/download/2.0.0/NLLB_"
# folder, address, size in MB, and for each file inside: name there -> (name here, SHA-256). A name of "" means the download is the file itself.
PACKS: dict[str, list[tuple[str, str, int, dict[str, tuple[str, str]]]]] = {
    "voice": [
        ("speech", SPEECH + "sherpa-onnx-whisper-turbo.tar.bz2", 564, {
            "turbo-decoder.int8.onnx": ("turbo-decoder.int8.onnx", "20accd02388482eb3a46bd615631adfdc85e1eb2c7db9ea3f02a40ffe6b81547"),
            "turbo-encoder.int8.onnx": ("turbo-encoder.int8.onnx", "b02dcdf54f348741e93fe732b67d933c8dcb6735655f710640143081db38878b"),
            "turbo-tokens.txt": ("turbo-tokens.txt", "b34b360dbb493e781e479794586d661700670d65564001f23024971d1f2fa126")}),
        ("speech", SPEECH + "sherpa-onnx-omnilingual-asr-1600-languages-1B-ctc-v2-int8-2026-02-05.tar.bz2", 787, {
            "model.int8.onnx": ("sounds.int8.onnx", "8af72da192fc2c8567c328d4f8059bdf47f182a0369077893c295ef39740c637"),
            "tokens.txt": ("sounds-tokens.txt", "7d99997ef207ff14c2cfe825f2aa037528ea250113cc3c6392bfe49326884ba6")}),
    ],
    "translate": [
        ("translate", "https://raw.githubusercontent.com/niedev/RTranslator/v2.00/app/src/main/assets/sentencepiece_bpe.model", 5, {"": ("words.model", "14bb8dfb35c0ffdea7bc01e56cea38b9e3d5efcdcb9c251d6b40538e1aab555a")}),
        ("translate", NLLB + "cache_initializer.onnx", 25, {"": ("cache_initializer.onnx", "4150b3cba7db9487a94e3b693f79d0f89772e75d80bffd0e60b06de1b574e3d9")}),
        ("translate", NLLB + "decoder.onnx", 179, {"": ("decoder.onnx", "86028825495fc34085c7ebb80fb5f0eaa18ac6600f9d4dbc55bc731cc6981159")}),
        ("translate", NLLB + "encoder.onnx", 266, {"": ("encoder.onnx", "9b25d62f4875e5087ffde53c2794308c07f60f4c77670fc5bbfe308a1ef88cd9")}),
        ("translate", NLLB + "embed_and_lm_head.onnx", 525, {"": ("embed_and_lm_head.onnx", "2745a6f932237b8bb0c35ded54987ea3fc455b696215d48d32271c28c785dd50")}),
    ],
}
log = logging.getLogger("azad_ledger.models")
_state: dict = {"running": False, "done_mb": 0, "total_mb": 0, "error": None, "what": None}
_lock = threading.Lock()


def missing(pack: str) -> list[tuple[str, str, int, dict[str, tuple[str, str]]]]:
    root = get_settings().models_dir
    return [x for x in PACKS[pack] if not all((root / x[0] / here).exists() for here, _ in x[3].values())]


def progress() -> dict:
    """`voice` works with the first model alone; `voice_best` needs both."""
    from .ocr import speech, translator

    return {**_state, "ready": speech.available(), "voice": speech.available(), "voice_best": speech.better(), "translate": translator.available(), "sizes": {p: sum(x[2] for x in missing(p)) for p in PACKS}}


def start(what: str = "all") -> bool:
    """Used by the Settings page: download in the background while people keep working."""
    packs = list(PACKS) if what == "all" else [what]
    with _lock:
        if _state["running"] or not any(missing(p) for p in packs):
            return False
        _state.update(running=True, done_mb=0, total_mb=sum(x[2] for p in packs for x in missing(p)), error=None, what=what)

    def work() -> None:
        try:
            for p in packs:
                if not fetch(p):
                    _state["error"] = "The download did not finish. Check the internet and free space (5 GB), then press the button again. It continues with what is missing."
                    return
            if "translate" in packs:
                from .services import english

                english.in_background()  # cases that are already here get their English now
        except Exception as exc:
            log.exception("a download stopped")
            _state["error"] = f"The download stopped ({type(exc).__name__}). Please try again."
        finally:
            _state["running"] = False

    threading.Thread(target=work, daemon=True, name="models").start()
    return True


class Counted:
    """Reads the download as a stream and shows how far it is."""

    def __init__(self, r, size_mb: int) -> None:
        self.r, self.size, self.n, self.before, self.shown = r, size_mb, 0, _state["done_mb"], 0.0

    def read(self, size: int = -1) -> bytes:
        b = self.r.read(size)
        self.n += len(b)
        _state["done_mb"] = self.before + min(self.size, round(self.n / 1e6))
        if time.time() - self.shown > 1:
            self.shown = time.time()
            print(f"\r  {self.n / 1e6:,.0f} of {self.size:,} MB", end="", flush=True)
        return b


def keep(src: IO[bytes] | Counted, to: Path, sha: str) -> bool:
    """Written under another name first and checked, so a broken file is never used."""
    part, h = to.with_name(to.name + ".part"), hashlib.sha256()
    with part.open("wb") as out:
        while block := src.read(1 << 20):
            out.write(block)
            h.update(block)
    if h.hexdigest() != sha:
        part.unlink()
        print(f"\n{to.name} arrived damaged. Please run this again.")
        return False
    part.replace(to)
    return True


def fetch(pack: str) -> bool:
    for sub, url, size, files in missing(pack):
        folder = get_settings().models_dir / sub
        folder.mkdir(parents=True, exist_ok=True)
        before = _state["done_mb"]
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                stream = Counted(r, size)
                if "" in files:
                    if not keep(stream, folder / files[""][0], files[""][1]):
                        return False
                else:
                    with tarfile.open(fileobj=stream, mode="r|bz2") as tar:  # type: ignore[call-overload]
                        for m in tar:
                            name = Path(m.name).name
                            if name in files and m.isfile() and "test" not in m.name and (src := tar.extractfile(m)) and not keep(src, folder / files[name][0], files[name][1]):
                                return False
        except OSError as exc:
            print(f"\nThe download did not finish ({type(exc).__name__}). The app works without it; run this again later:  python -m app.get_voice_model")
            return False
        _state["done_mb"] = before + size
        print()
    return not missing(pack)


def main() -> int:
    if "missing" in sys.argv[1:]:  # used by start_windows.bat: 0 when everything is here
        return 1 if any(missing(p) for p in PACKS) else 0
    packs = [a for a in sys.argv[1:] if a in PACKS] or list(PACKS)
    names = {"voice": "Voice to text", "translate": "Translation into English"}
    ok = True
    for p in packs:
        if not missing(p):
            print(f"{names[p]} is already here.")
            continue
        print(f"{names[p]}: downloading {sum(x[2] for x in missing(p)):,} MB. This happens once.")
        done = fetch(p)
        print(f"{names[p]} is ready." if done else f"{names[p]} is not complete. Please run this again.")
        ok = ok and done
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
