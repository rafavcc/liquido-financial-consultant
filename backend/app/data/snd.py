def parse_incentivadas(texto: str) -> dict[str, bool]:
    """Código da debênture -> é incentivada (Lei 12.431)? Arquivo do SND, separado por tab."""
    linhas = texto.splitlines()
    inicio = next((i for i, l in enumerate(linhas) if l.startswith("Codigo do Ativo")), None)
    if inicio is None:
        raise ValueError("arquivo do SND sem cabeçalho")
    cab = [c.strip() for c in linhas[inicio].split("\t")]
    try:
        col = cab.index("Deb. Incent. (Lei 12.431)")
    except ValueError:
        raise ValueError("arquivo do SND sem a coluna de debêntures incentivadas") from None
    out: dict[str, bool] = {}
    for linha in linhas[inicio + 1 :]:
        c = linha.split("\t")
        if len(c) <= col or not c[0].strip():
            continue
        out[c[0].strip()] = c[col].strip().upper() == "S"
    return out
