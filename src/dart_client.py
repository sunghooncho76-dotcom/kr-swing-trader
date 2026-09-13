"""금융감독원 DART Open API 클라이언트 (공시 수집).

Phase 1: 공시검색(list.json) 호출.
주의: DART는 종목코드가 아니라 고유번호(corp_code, 8자리)로 조회한다.
corp_code 매핑표는 corpCode.xml(zip)로 제공되며, 이 매핑 다운로드/캐시는
Phase 4(이벤트 오버레이)에서 구현한다. 여기서는 기간·유형별 목록 조회의
기본 래퍼만 둔다.
"""
from __future__ import annotations

from typing import Any

import requests

from config import CFG
from src.utils import get_logger

log = get_logger("dart")

BASE = "https://opendart.fss.or.kr/api"


class DartError(RuntimeError):
    pass


class DartClient:
    def __init__(self, cfg=CFG):
        self.key = cfg.dart_api_key
        self._session = requests.Session()

    def list_disclosures(self, bgn_de: str, end_de: str,
                         corp_code: str | None = None,
                         pblntf_ty: str | None = None,
                         page_no: int = 1, page_count: int = 100) -> list[dict[str, Any]]:
        """기간 내 공시 목록. 날짜는 'YYYYMMDD'.

        pblntf_ty: 공시유형(A=정기, B=주요사항, C=발행, D=지분, ...). None이면 전체.
        corp_code: 특정 회사만. None이면 전체 시장.
        """
        if not self.key:
            raise DartError("DART_API_KEY 미설정")
        params: dict[str, Any] = {
            "crtfc_key": self.key,
            "bgn_de": bgn_de,
            "end_de": end_de,
            "page_no": page_no,
            "page_count": page_count,
        }
        if corp_code:
            params["corp_code"] = corp_code
        if pblntf_ty:
            params["pblntf_ty"] = pblntf_ty

        r = self._session.get(f"{BASE}/list.json", params=params, timeout=10)
        if r.status_code != 200:
            raise DartError(f"list.json HTTP {r.status_code}")
        data = r.json()
        status = data.get("status")
        # 000 정상, 013 = 조회 데이터 없음
        if status == "013":
            return []
        if status != "000":
            raise DartError(f"DART 오류 {status}: {data.get('message')}")
        return data.get("list", [])
