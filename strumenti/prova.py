"""Prova l'app con dati FINTI, in un colpo solo e senza chiave Garmin. / Try the app with made-up data, no Garmin key needed.

python strumenti/prova.py          → un anno di allenamenti finti
python strumenti/prova.py poco     → pochi dati, come chi ha appena iniziato

I dati finti stanno in una cartella temporanea: quelli veri non vengono toccati. Usa la porta 8766, così può
stare accesa insieme all'app vera. Per spegnerla: Ctrl+C.
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("GARMIN_APP_DATI", str(Path(tempfile.gettempdir()) / ("oltrepasso-poco" if "poco" in sys.argv else "oltrepasso-prova")))
os.environ.setdefault("PORTA", "8766")
sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]

import demo  # noqa: E402
import server  # noqa: E402

if __name__ == "__main__":
    demo.main()
    if "--non-aprire" not in sys.argv:
        sys.argv.append("--apri")
    server.main()
