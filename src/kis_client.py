"""한국투자증권(KIS) Open API 클라이언트.

Phase 1 범위:
  - OAuth 접근토큰 발급 · 파일 캐시 · 자동 갱신(유효 24h)
  - REST 호출 유량 제한(초당 N건)
  - 현재가(inquire-price)         tr_id FHKST01010100
  - 일봉(inquire-daily-itemchartprice) tr_id FHKST03010100
  - 종목별 투자자매매동향(inquire-investor) tr_id FHKST01010900  (개인/외국인/기관 순매수)

주문(order) 기능은 Phase 4에서 추가한다(hashkey 발급 스텁만 둠).
tr_id는 실전 기준. 모의투자는 일부 조회 tr_id가 동일하나, 주문계 tr_id는 접두사가
다르다(실전 T/J → 모의 V). 주문 구현 시 분기 처리한다.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from typing import Any

import requests

from config import CFG
from src.utils import RateLimiter, get_logger, now_kst, today_kst_str

log = get_logger("kis")


class KISError(RuntimeError):
    pass


class KISClient:
    def __init__(self, cfg=CFG):
        self.cfg = cfg
        self.base = cfg.kis_base_url
        self._token: str | None = None
        self._token_expire: datetime | None = None
        self._limiter = RateLimiter(cfg.rest_calls_per_sec)
        self._session = requests.Session()

    # ---------------------------------------------------------------- token
    def _load_cached_token(self) -> bool:
        p = self.cfg.token_cache_path
        if not p.exists():
            return False
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if data.get("is_paper") != self.cfg.is_paper:
                return False  # 실전/모의 토큰 혼용 방지
            exp = datetime.fromisoformat(data["expire"])
            if exp - timedelta(minutes=10) > now_kst():
                self._token = data["token"]
                self._token_expire = exp
                return True
        except Exception as e:  # noqa: BLE001
            log.warning("토큰 캐시 읽기 실패: %s", e)
        return False

    def _save_cached_token(self) -> None:
        try:
            self.cfg.token_cache_path.write_text(json.dumps({
                "token": self._token,
                "expire": self._token_expire.isoformat() if self._token_expire else None,
                "is_paper": self.cfg.is_paper,
            }), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            log.warning("토큰 캐시 저장 실패: %s", e)

    def get_access_token(self, force: bool = False) -> str:
        if not force and self._token and self._token_expire \
                and self._token_expire - timedelta(minutes=10) > now_kst():
            return self._token
        if not force and self._load_cached_token():
            return self._token  # type: ignore[return-value]

        url = f"{self.base}/oauth2/tokenP"
        body = {
            "grant_type": "client_credentials",
            "appkey": self.cfg.kis_app_key,
            "appsecret": self.cfg.kis_app_secret,
        }
        r = self._session.post(url, json=body, timeout=10)
        if r.status_code != 200:
            raise KISError(f"토큰 발급 실패 [{r.status_code}]: {r.text}")
        data = r.json()
        self._token = data["access_token"]
        # 응답의 access_token_token_expired 또는 expires_in(초) 사용
        secs = int(data.get("expires_in", 60 * 60 * 24))
        self._token_expire = now_kst() + timedelta(seconds=secs)
        self._save_cached_token()
        log.info("접근토큰 발급 완료 (만료 %s)", self._token_expire.strftime("%m-%d %H:%M"))
        return self._token

    # -------------------------------------------------------------- request
    def _headers(self, tr_id: str, extra: dict | None = None) -> dict:
        h = {
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {self.get_access_token()}",
            "appkey": self.cfg.kis_app_key,
            "appsecret": self.cfg.kis_app_secret,
            "tr_id": tr_id,
            "custtype": "P",  # 개인
        }
        if extra:
            h.update(extra)
        return h

    def _get(self, path: str, tr_id: str, params: dict, retries: int = 2) -> dict:
        url = f"{self.base}{path}"
        last_err: Exception | None = None
        for attempt in range(retries + 1):
            self._limiter.acquire()
            try:
                r = self._session.get(url, headers=self._headers(tr_id),
                                      params=params, timeout=10)
            except requests.RequestException as e:
                last_err = e
                time.sleep(0.5 * (attempt + 1))
                continue
            if r.status_code == 200:
                data = r.json()
                # rt_cd "0" 정상. 그 외는 에러 메시지 포함
                if str(data.get("rt_cd", "0")) not in ("0", ""):
                    raise KISError(f"{tr_id} 응답 오류: {data.get('msg1')} ({data.get('msg_cd')})")
                return data
            if r.status_code in (429, 500, 502, 503):  # 일시 오류 재시도
                last_err = KISError(f"[{r.status_code}] {r.text}")
                time.sleep(0.6 * (attempt + 1))
                continue
            raise KISError(f"{tr_id} HTTP {r.status_code}: {r.text}")
        raise KISError(f"{tr_id} 요청 실패: {last_err}")

    # --------------------------------------------------------------- quotes
    def get_current_price(self, code: str) -> dict[str, Any]:
        """주식 현재가 시세. 반환은 output 딕셔너리(현재가·등락률·거래량 등)."""
        data = self._get(
            "/uapi/domestic-stock/v1/quotations/inquire-price",
            "FHKST01010100",
            {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code},
        )
        return data.get("output", {})

    def get_daily_ohlcv(self, code: str, start: str, end: str,
                        adjusted: bool = True) -> list[dict[str, Any]]:
        """국내주식 기간별시세(일봉). start/end 는 'YYYYMMDD'.

        반환: 최신→과거 순의 일봉 레코드 리스트. 각 레코드 키는 KIS 원본
        (stck_bsop_date, stck_oprc, stck_hgpr, stck_lwpr, stck_clpr, acml_vol, acml_tr_pbmn 등).
        """
        data = self._get(
            "/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice",
            "FHKST03010100",
            {
                "FID_COND_MRKT_DIV_CODE": "J",
                "FID_INPUT_ISCD": code,
                "FID_INPUT_DATE_1": start,
                "FID_INPUT_DATE_2": end,
                "FID_PERIOD_DIV_CODE": "D",          # D/W/M/Y
                "FID_ORG_ADJ_PRC": "0" if adjusted else "1",  # 0=수정주가
            },
        )
        return data.get("output2", []) or []

    def get_investor_trend(self, code: str) -> list[dict[str, Any]]:
        """종목별 투자자매매동향(최근 약 30일). 개인/외국인/기관 순매수 수량·금액.

        반환 레코드 주요 키:
          stck_bsop_date(일자), prsn_ntby_qty(개인 순매수 수량),
          frgn_ntby_qty(외국인 순매수 수량), orgn_ntby_qty(기관 순매수 수량),
          + *_ntby_tr_pbmn(순매수 금액) 계열.
        """
        data = self._get(
            "/uapi/domestic-stock/v1/quotations/inquire-investor",
            "FHKST01010900",
            {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code},
        )
        return data.get("output", []) or []

    # ---------------------------------------------------------------- order
    def get_hashkey(self, body: dict) -> str:
        """주문 바디 해시키 발급(주문 API용, Phase 4에서 사용)."""
        url = f"{self.base}/uapi/hashkey"
        r = self._session.post(url, headers={
            "content-type": "application/json; charset=utf-8",
            "appkey": self.cfg.kis_app_key,
            "appsecret": self.cfg.kis_app_secret,
        }, data=json.dumps(body), timeout=10)
        if r.status_code != 200:
            raise KISError(f"hashkey 실패 [{r.status_code}]: {r.text}")
        return r.json()["HASH"]
