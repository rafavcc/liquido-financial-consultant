from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.data.bruto import BrutoError, BrutoUnavailable, FixtureBrutoClient
from app.data.market import FixtureFetchers
from app.main import create_app

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "market"
TODAY = date(2026, 11, 19)
BRUTO = Path(__file__).resolve().parents[1] / "fixtures" / "bruto"


class DownBruto(FixtureBrutoClient):
    def _read(self, name):
        raise BrutoUnavailable("Bruto fora do ar")

    def link(self, name, cod_inst):
        raise BrutoUnavailable("Bruto fora do ar")


class RefusingBruto(FixtureBrutoClient):
    def link(self, name, cod_inst):
        raise BrutoError(400, "Instituição 0 não está na base do IF.data")


def make(tmp_path, bruto) -> TestClient:
    return TestClient(create_app(tmp_path / "db.sqlite", fetchers=FixtureFetchers(FIXTURES), today_fn=lambda: TODAY, bruto=bruto))


def produto(**kw):
    base = {"id": "", "tipo": "CDB", "nome": "CDB Teste", "emissor": "Banco Teste", "plataforma": "XP",
            "indexador": "PCT_CDI", "taxa": "1.10", "data_vencimento": "2028-11-16", "valor_minimo": "1000",
            "liquidez": "NO_VENCIMENTO"}  # fmt: skip
    return {**base, **kw}


def test_get_fgc_aplica_limites_do_liquido(tmp_path):
    c = make(tmp_path, FixtureBrutoClient(BRUTO))
    d = c.get("/api/fgc").json()
    assert d["disponivel"] is True and d["limite"] == "250000" and d["aviso_pct"] == "0.80"
    jf = d["grupos"][0]
    assert jf["rotulo"] == "J&F" and jf["pct_limite"] == "0.9536" and jf["status"] == "aviso" and jf["folga"] == "11600.00"
    assert jf["posicoes"][0] == {"nome": "CDB Original 107% CDI", "instituicao": "xp", "valor": "120100.00", "data": "2026-11-30"}
    assert [g["rotulo"] for g in d["grupos"]] == ["J&F", "BANCO BTG PACTUAL S.A.", "Banco Gama S.A."]
    assert d["totais"] == {"coberto": "368400.00", "protegido": "368400.00", "teto_4_anos": "1000000", "excede_teto": False}
    assert d["base"] == {"data_base": "2026-06", "verificado_em": "2026-12-07T12:00:00+00:00", "erro": None, "desatualizada": False}
    assert d["juncoes"] == [{"id": 1, "rotulo": "J&F", "membros": ["C0080903", "C0088022"]}]

    s = c.get("/api/settings").json()
    s["fgc_limite"] = "200000"
    assert c.put("/api/settings", json=s).status_code == 200
    jf = c.get("/api/fgc").json()["grupos"][0]
    assert jf["status"] == "acima" and jf["folga"] == "0"


def test_sem_vinculo_junta_grafias_e_esconde_o_que_voce_nao_tem(tmp_path):
    c = make(tmp_path, FixtureBrutoClient(BRUTO))
    for nome, emissor in (("CDB Zeta 110%", "Banco Zeta"), ("CDB Gama 2028", "BANCO GAMA"), ("CDB Gama Invest", "Gama Invest"),
                          ("CDB BTG 2030", "BTG PACTUAL"), ("CDB Original", "Banco Original")):
        assert c.post("/api/products", json=produto(nome=nome, emissor=emissor)).status_code == 201
    assert c.post("/api/products", json=produto(nome="LCD BNDES", emissor="BNDES", tipo="LCD", data_vencimento="2029-11-16")).status_code == 201
    sv = c.get("/api/fgc").json()["sem_vinculo"]
    assert sv == [
        {"chave": "INST:11111111", "nomes": ["Banco Gama S.A.", "BANCO GAMA", "Gama Invest"], "total": "50000.00",
         "provavel": "BANCO GAMA S.A.", "ja_tem": "50000.00", "ofertas": ["CDB Gama 2028", "CDB Gama Invest"],
         "sugestoes": [{"cod_inst": "11111111", "nome": "BANCO GAMA S.A.", "segmento": "Banco Múltiplo", "ativa": True,
                        "data_base": "202606"}]},
        {"chave": "C0080336", "nomes": ["BTG PACTUAL"], "total": "0", "provavel": "BANCO BTG PACTUAL S.A.", "ja_tem": "80000.00",
         "ofertas": ["CDB BTG 2030"],
         "sugestoes": [{"cod_inst": "30306294", "nome": "BANCO BTG PACTUAL S.A.", "segmento": "Banco Múltiplo", "ativa": True,
                        "data_base": "202606"}]},
    ]  # Banco Zeta: oferta de um grupo onde você não tem nada, não aparece


def test_get_fgc_bruto_fora(tmp_path):
    d = make(tmp_path, DownBruto(BRUTO)).get("/api/fgc").json()
    assert d["disponivel"] is False and d["motivo"] == "Bruto fora do ar" and d["grupos"] == []


def test_vinculo_erro_do_bruto_repassa_400(tmp_path):
    r = make(tmp_path, RefusingBruto(BRUTO)).post("/api/fgc/vinculos", json={"nomes": ["X"], "cod_inst": "0"})
    assert r.status_code == 400 and r.json()["detail"] == "Instituição 0 não está na base do IF.data"


def test_escrita_com_bruto_fora_503(tmp_path):
    r = make(tmp_path, DownBruto(BRUTO)).post("/api/fgc/vinculos", json={"nomes": ["X"], "cod_inst": "0"})
    assert r.status_code == 503 and r.json()["detail"] == "Bruto fora do ar"


def test_rotas_de_escrita_e_busca(tmp_path):
    c = make(tmp_path, FixtureBrutoClient(BRUTO))
    assert c.post("/api/fgc/vinculos", json={"nomes": ["Banco Gama S.A.", "BANCO GAMA"], "cod_inst": "11111111"}).status_code == 200
    assert c.delete("/api/fgc/vinculos", params={"nome": "Banco Gama S.A."}).status_code == 204
    assert c.post("/api/fgc/juncoes", json={"rotulo": "G", "membros": ["A", "B"]}).status_code == 200
    assert c.delete("/api/fgc/juncoes/1").status_code == 204
    assert c.get("/api/fgc/instituicoes", params={"q": "midway"}).json()[0]["cod_inst"] == "09464032"
    assert c.post("/api/fgc/atualizar-base").json()["base"]["data_base"] == "2026-06"


def _alert_codes(resp) -> dict[str, set[str]]:
    out = {}
    for sec in ("vence_ate_data", "vence_depois"):
        for r in resp[sec]:
            out[r["product"]["nome"]] = {a["code"] for a in r["alertas"]}
    return out


def test_simulate_alerta_conglomerado(tmp_path):
    for bruto, esperado in ((FixtureBrutoClient(BRUTO), "FGC_CONGLOMERADO"), (DownBruto(BRUTO), "FGC_INDISPONIVEL"), (None, None)):
        c = make(tmp_path / str(esperado), bruto)
        assert c.post("/api/products", json=produto(nome="CDB Original", emissor="Banco Original")).status_code == 201
        resp = c.post("/api/simulate", json={"valor": "15000", "data_alvo": "2029-01-01"}).json()
        codes = _alert_codes(resp)["CDB Original"]
        novos = codes & {"FGC_CONGLOMERADO", "FGC_INDISPONIVEL", "FGC_SEM_VINCULO"}
        assert novos == ({esperado} if esperado else set()), (esperado, codes)


def test_simulate_so_pede_vinculo_quando_voce_ja_tem_algo_no_grupo(tmp_path):
    c = make(tmp_path, FixtureBrutoClient(BRUTO))
    for nome, emissor in (("CDB Zeta", "Banco Zeta"), ("CDB BTG", "BTG PACTUAL")):
        assert c.post("/api/products", json=produto(nome=nome, emissor=emissor)).status_code == 201
    codes = _alert_codes(c.post("/api/simulate", json={"valor": "15000", "data_alvo": "2029-01-01"}).json())
    assert not codes["CDB Zeta"] & {"FGC_CONGLOMERADO", "FGC_INDISPONIVEL", "FGC_SEM_VINCULO"}
    assert "FGC_SEM_VINCULO" in codes["CDB BTG"]


class GarbageBruto(FixtureBrutoClient):
    def exposure(self):
        return {"groups": [{"key": "X"}]}

    def resolve(self, names, suggestions=True):
        return {"results": {n: {"linked": True, "label": "X", "total": "abc", "as_of": "ontem"} for n in names}}


def test_resposta_estranha_do_bruto_nao_derruba(tmp_path):
    c = make(tmp_path, GarbageBruto(BRUTO))
    d = c.get("/api/fgc").json()
    assert d["disponivel"] is False and d["motivo"] == "Bruto respondeu algo inesperado"
    assert c.post("/api/products", json=produto(nome="CDB Original", emissor="Banco Original")).status_code == 201
    r = c.post("/api/simulate", json={"valor": "15000", "data_alvo": "2029-01-01"})
    assert r.status_code == 200
    assert "FGC_INDISPONIVEL" in _alert_codes(r.json())["CDB Original"]


def test_grupo_lista_emissores_vinculados(tmp_path):
    c = make(tmp_path, FixtureBrutoClient(BRUTO))
    assert c.post("/api/products", json=produto(nome="CDB Original", emissor="Banco Original")).status_code == 201
    jf = c.get("/api/fgc").json()["grupos"][0]
    assert jf["emissores"] == ["Banco Original", "Banco Original S.A.", "PicPay Bank"]
    assert jf["emissores_auto"] == []
    btg = c.get("/api/fgc").json()["grupos"][1]
    assert btg["emissores"] == ["Banco Pan S.A."] and btg["emissores_auto"] == ["Banco Pan S.A."]  # vinculado sozinho pelo Bruto
