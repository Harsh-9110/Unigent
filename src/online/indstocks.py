"""Private, read-only INDstocks daily history. No general-purpose HTTP client."""

import csv
import http.client
import io
import json
import re
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from src.data.records import IST, DataError, number, price

MASTER = "/market/instruments?source=equity"
DAILY = "/market/historical/1day"
CODE = r"NSE_[1-9][0-9]{0,11}"
PATH = re.compile(
    re.escape(DAILY) + rf"\?scrip-codes={CODE}(?:,{CODE}){{0,4}}&start_time=[0-9]+&end_time=[0-9]+"
)
MAX_BYTES = 16 * 1024 * 1024
type History = dict[str, dict[date, tuple[str, ...]]]


def fetch(path: str, token: str) -> bytes:
    if path != MASTER and not PATH.fullmatch(path):
        raise DataError("only NSE daily prices and equity metadata are allowed")
    if not re.fullmatch(r"[!-~]{1,8192}", token):
        raise DataError("invalid token format")
    connection = http.client.HTTPSConnection("api.indstocks.com", timeout=20)
    try:
        # No redirect handling, proxy discovery, cookie jar, SDK or retries.
        connection.request("GET", path, headers={"Authorization": token})
        response = connection.getresponse()
        if response.status in (401, 403):
            raise DataError("INDstocks denied access. Check token expiry and permissions.")
        if response.status == 429:
            raise DataError("INDstocks rate limit reached. Try later.")
        if response.status != 200:
            raise DataError("INDstocks did not return a successful response")
        raw = response.read(MAX_BYTES + 1)
        if not raw or len(raw) > MAX_BYTES:
            raise DataError("empty or oversized INDstocks response")
        return raw
    except (OSError, http.client.HTTPException):
        raise DataError("INDstocks connection failed") from None
    finally:
        connection.close()


def midnight(d: date) -> int:
    diff = datetime.combine(d, time.min, IST) - datetime(1970, 1, 1, tzinfo=UTC)
    return diff // timedelta(milliseconds=1)


def daily_path(codes: list[str], start: date, end: date) -> str:
    if (
        not 1 <= len(codes) <= 5
        or len(set(codes)) != len(codes)
        or any(not re.fullmatch(CODE, c) for c in codes)
    ):
        raise DataError("need one to five distinct NSE cash codes")
    if not 0 <= (end - start).days < 365 or end == date.max:
        raise DataError("choose 1 to 365 calendar days")
    return f"{DAILY}?scrip-codes={','.join(codes)}&start_time={midnight(start)}&end_time={midnight(end + timedelta(days=1))}"


def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out = dict(pairs)
    if len(out) != len(pairs):
        raise DataError("duplicate response field")
    return out


def quote(value: object) -> str:
    if not isinstance(value, (int, Decimal)) or isinstance(value, bool):
        raise DataError("invalid price type")
    if isinstance(value, Decimal):
        scale = value.as_tuple().exponent
        if not isinstance(scale, int) or not -18 <= scale <= 18:
            raise DataError("unsupported scale")
    result = format(value, "f") if isinstance(value, Decimal) else str(value)
    price(result)
    return result


def decode(raw: bytes, codes: list[str], start: date, end: date) -> History:
    daily_path(codes, start, end)
    try:
        obj = json.loads(raw, parse_float=Decimal, object_pairs_hook=unique)
        if obj["success"] is not True or obj.get("errors") or set(obj["data"]) != set(codes):
            raise DataError("incomplete response")
        result: History = {}
        for code in codes:
            rows = obj["data"][code]["candles"]
            if not isinstance(rows, list) or not 1 <= len(rows) <= 365:
                raise DataError("invalid candle count")
            series = result[code] = {}
            for row in rows:
                ts = row["ts"]
                if type(ts) is not int or not midnight(start) <= ts * 1000 < midnight(
                    end + timedelta(days=1)
                ):
                    raise DataError("invalid candle time")
                session = datetime.fromtimestamp(ts, IST).date()
                if session in series or type(row["v"]) is not int:
                    raise DataError("duplicate date or invalid volume")
                volume = number(str(row["v"]), "volume")
                values = tuple(quote(row[k]) for k in "ohlc")
                o, h, lo, c = map(price, values)
                if not lo <= min(o, c) <= max(o, c) <= h:
                    raise DataError("invalid OHLC")
                series[session] = (*values, str(volume))
        return result
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OverflowError,
        RecursionError,
        OSError,
    ):
        # Keep provider data, echoed credentials and holdout values out of logs.
        raise DataError("invalid, incomplete or duplicate daily candle data") from None


def resolve(raw: bytes, names: dict[str, str]) -> dict[str, str]:
    """Match each verified current symbol and ISIN against the NSE EQ master."""
    result: dict[str, str] = {}
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        cols = reader.fieldnames or []
        if len(set(cols)) != len(cols) or not {
            "EXCH",
            "SERIES",
            "ISIN",
            "TRADING_SYMBOL",
            "SECURITY_ID",
        } <= set(cols):
            raise DataError("unexpected columns")
        for row in reader:
            if row["EXCH"] != "NSE" or row["SERIES"] != "EQ" or row["ISIN"] not in names:
                continue
            isin = row["ISIN"]
            symbol = row["TRADING_SYMBOL"]
            code = "NSE_" + row["SECURITY_ID"]
            if (
                None in row
                or isin in result
                or code in result.values()
                or not re.fullmatch(CODE, code)
                or symbol not in {names[isin], names[isin] + "-EQ"}
            ):
                raise DataError("ambiguous identity")
            result[isin] = code
        if result.keys() != names.keys():
            raise DataError("missing symbol")
    except (ValueError, TypeError, csv.Error, KeyError):
        raise DataError("cannot uniquely verify every NSE EQ symbol and ISIN") from None
    return result


def identify(raw: bytes, symbols: list[str]) -> dict[str, str]:
    """Bootstrap the fixed forward universe from unique EQ master matches."""
    if (
        len(symbols) != 5
        or len(set(symbols)) != 5
        or any(not re.fullmatch(r"[A-Z0-9&.-]{1,32}", s) for s in symbols)
    ):
        raise DataError("enter five distinct NSE trading symbols")
    names: dict[str, str] = {}
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        for row in reader:
            if row["EXCH"] != "NSE" or row["SERIES"] != "EQ":
                continue
            symbol = row["TRADING_SYMBOL"].removesuffix("-EQ")
            if symbol in symbols:
                isin = row["ISIN"]
                if (
                    symbol in names.values()
                    or isin in names
                    or not re.fullmatch(r"IN[A-Z0-9]{9}[0-9]", isin)
                ):
                    raise DataError("duplicate mapping")
                names[isin] = symbol
    except (ValueError, TypeError, csv.Error, KeyError, AttributeError):
        raise DataError("ambiguous or invalid NSE master") from None
    if set(names.values()) != set(symbols):
        raise DataError("cannot match all five NSE EQ symbols")
    return names
