import json

import pytest

from kquant import config as C
from kquant.broker.kis import KISBroker


class Resp:
    def __init__(self, d):
        self.d = d

    def raise_for_status(self):
        pass

    def json(self):
        return self.d


class FakeSession:
    def __init__(self):
        self.calls = []

    def post(self, url, **kw):
        self.calls.append(("POST", url, kw))
        return Resp({"access_token": "tok", "expires_in": 86400})

    def request(self, method, url, headers=None, **kw):
        self.calls.append((method, url, {"headers": headers, **kw}))
        if "inquire-price" in url:
            return Resp({"rt_cd": "0", "output": {"stck_prpr": "35050", "prdy_ctrt": "1.2",
                                                  "iscd_stat_cls_code": "53", "vi_cls_code": "N"}})
        if "order-cash" in url:
            return Resp({"rt_cd": "0", "msg1": "주문 전송 완료", "output": {"ODNO": "0001", "KRX_FWDG_ORD_ORGNO": "91252"}})
        return Resp({"rt_cd": "0", "output1": [{"pdno": "069500", "hldg_qty": "10", "pchs_avg_pric": "34000", "prpr": "35050"}],
                     "output2": [{"dnca_tot_amt": "9000000", "tot_evlu_amt": "9350500"}]})


@pytest.fixture
def kis(tmp_path, monkeypatch):
    for k, v in {"KIS_APP_KEY": "k", "KIS_APP_SECRET": "s", "KIS_ACCOUNT_NO": "12345678"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("KIS_BASE_URL", raising=False)
    s = FakeSession()
    return KISBroker(str(tmp_path), session=s, min_interval=0), s


def test_kis_defaults_to_mock_and_uses_mock_tr(kis):
    b, s = kis
    assert b.mock and "openapivts" in b.base
    q = b.get_quote("069500")
    assert q.price == 35050 and "투자경고" in q.flags
    r = b.place_limit("069500", "buy", 3, 35050)
    assert r.ok and r.order_id == "0001"
    m, url, kw = s.calls[-1]
    assert kw["headers"]["tr_id"] == "VTTC0012U" and kw["json"]["ORD_DVSN"] == "00"
    bal = b.get_balance()
    assert bal.holdings["069500"].qty == 10 and bal.equity == 9_350_500
    assert json.loads((b.token_file).read_text())["access_token"] == "tok"


def test_live_mode_requires_human_approval(monkeypatch):
    monkeypatch.setenv("KQUANT_LIVE_APPROVED", "no")
    with pytest.raises(SystemExit):
        C.assert_live_approved()
