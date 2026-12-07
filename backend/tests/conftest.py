import os
import tempfile
from pathlib import Path

# app.main instancia `app` na importação: aponta para um banco descartável antes de qualquer import
# integração com o Bruto desligada nos testes (regra 6: sem rede); cada teste injeta o seu cliente
os.environ.setdefault("LIQUIDO_BRUTO", "off")
os.environ.setdefault("LIQUIDO_DB", str(Path(tempfile.mkdtemp(prefix="liquido-tests-")) / "import.db"))
