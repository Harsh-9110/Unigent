"""Single-account delivery ledger. Holds never enter income or equity."""

from collections import defaultdict, deque
from dataclasses import dataclass, replace

from src.data.records import Action
from src.execution.orders import Fill, Order, State

from .journal import Journal


@dataclass(frozen=True)
class Balance:
    cash: int
    available: int
    sale_due: int
    dividend_due: int
    positions: dict[str, int]
    settled: dict[str, int]
    basis: int
    realised: int
    unrealised: int
    fees: int
    equity: int


@dataclass(frozen=True)
class Hold:
    order: Order
    fee: int
    qty: int
    budget: int | None = None

    @property
    def cash(self) -> int:
        fees = self.fee * self.qty if self.budget is None else self.budget
        return fees + (self.qty * self.order.limit if self.order.side == "BUY" else 0)


@dataclass(frozen=True)
class Lot:
    qty: int
    cost: int


class Ledger:
    def __init__(self, cash: int) -> None:
        if type(cash) is not int or cash <= 0:
            raise ValueError("invalid initial cash")
        self.initial = self.cash = cash
        self.journal = Journal()
        self.journal.post("opening", cash=cash, capital=-cash)
        self.sale_due = self.dividend_due = self.fees = self.realised = 0
        self.bought = self.sold = self.disposed = 0
        self._lots: dict[str, deque[Lot]] = defaultdict(deque)
        self._shares: dict[str, int] = defaultdict(int)
        self._unsettled: dict[str, int] = defaultdict(int)
        self._holds: dict[str, Hold] = {}
        self._seen: set[str] = set()
        self._fills: dict[str, Fill] = {}
        self._actions: dict[str, Action] = {}

    @property
    def available(self) -> int:
        return self.cash - sum(h.cash for h in self._holds.values())

    def position(self, i: str) -> int:
        return self._shares.get(i, 0)

    def projected_long(self, i: str) -> int:
        return self.position(i) + sum(
            h.qty
            for h in self._holds.values()
            if h.order.instrument_id == i and h.order.side == "BUY"
        )

    def free_shares(self, i: str) -> int:
        reserved = sum(
            h.qty
            for h in self._holds.values()
            if h.order.instrument_id == i and h.order.side == "SELL"
        )
        return self.position(i) - self._unsettled.get(i, 0) - reserved

    def reserve(self, order: Order, fee: int, *, budget: int | None = None) -> None:
        if order.order_id in self._seen:
            raise ValueError("DUPLICATE_ID")
        if order.state != State.NEW or type(fee) is not int or fee < 0:
            raise ValueError("invalid hold")
        if budget is not None and (type(budget) is not int or budget < 0 or fee):
            raise ValueError("invalid charge budget")
        h = Hold(order, fee, order.qty, budget)
        if order.side == "SELL" and order.qty > self.free_shares(order.instrument_id):
            raise ValueError("SHARES")
        if h.cash > self.available:
            raise ValueError("CASH")
        self._holds[order.order_id] = h
        self._seen.add(order.order_id)

    def release(self, order_id: str) -> None:
        del self._holds[order_id]

    def settle(self) -> None:
        if self.sale_due:
            self.journal.post(
                f"settle:{len(self._fills)}", cash=self.sale_due, sale_due=-self.sale_due
            )
        self.cash += self.sale_due
        self.sale_due = 0
        self._unsettled.clear()
        self._check()

    def _consume(self, i: str, qty: int) -> int:
        basis = 0
        while qty:
            lot = self._lots[i].popleft()
            take = min(qty, lot.qty)
            cost = lot.cost * take // lot.qty
            basis += cost
            if take < lot.qty:
                self._lots[i].appendleft(Lot(lot.qty - take, lot.cost - cost))
            qty -= take
        return basis

    def fund_fee(self, order_id: str, actual: int) -> bool:
        h = self._holds[order_id]
        if type(actual) is not int or actual < 0 or h.budget is None:
            raise ValueError("invalid actual charge")
        if actual > h.budget + self.available:
            return False
        self._holds[order_id] = replace(h, budget=actual)
        return True

    def post(self, f: Fill) -> bool:
        prior = self._fills.get(f.fill_id)
        if prior is not None:
            if prior != f:
                raise ValueError("conflicting fill ID")
            return False
        h = self._holds.get(f.order_id)
        if h is None:
            raise ValueError("unreserved fill")
        o = h.order
        i = f.instrument_id
        if (
            (i, f.side, f.step) != (o.instrument_id, o.side, o.eligible)
            or f.qty > h.qty
            or f.fee != (h.fee * f.qty if h.budget is None else h.budget)
        ):
            raise ValueError("fill does not match reservation")
        if (f.side == "BUY" and f.price > o.limit) or (f.side == "SELL" and f.price < o.limit):
            raise ValueError("fill breaches protection")
        amount = f.qty * f.price
        if f.side == "BUY":
            self._lots[i].append(Lot(f.qty, amount))
            self._shares[i] += f.qty
            self._unsettled[i] += f.qty
            self.cash -= amount
            self.bought += amount
            self.journal.post("trade:" + f.fill_id, inventory=amount, cash=-amount)
        else:
            cost = self._consume(i, f.qty)
            self.disposed += cost
            self.realised += amount - cost
            self.sold += amount
            self._shares[i] -= f.qty
            self.sale_due += amount
            self.journal.post(
                "trade:" + f.fill_id, sale_due=amount, inventory=-cost, realised=cost - amount
            )
        if f.fee:
            self.journal.post("fee:" + f.fill_id, fees=f.fee, cash=-f.fee)
        self.cash -= f.fee
        self.fees += f.fee
        if f.qty == h.qty:
            self.release(f.order_id)
        else:
            self._holds[f.order_id] = replace(
                h, qty=h.qty - f.qty, budget=None if h.budget is None else 0
            )
        self._fills[f.fill_id] = f
        self._check()
        return True

    def apply(self, a: Action) -> None:
        if any(
            type(v) is not int for v in (a.numerator, a.denominator, a.cash_paise, a.previous_close)
        ):
            raise ValueError("integer corporate action terms required")
        if a.action_id in self._actions:
            if self._actions[a.action_id] != a:
                raise ValueError("conflicting action ID")
            return
        i = a.instrument_id
        if a.kind == "DIVIDEND" and a.cash_paise > 0:
            income = self.position(i) * a.cash_paise
            if income:
                self.journal.post("income:" + a.action_id, dividend_due=income, dividend=-income)
            self.dividend_due += income
        elif a.kind in {"BONUS", "SPLIT"} and min(a.numerator, a.denominator) > 0:
            if any(h.order.instrument_id == i for h in self._holds.values()) or self._unsettled.get(
                i
            ):
                raise ValueError("settle and cancel before changing units")
            n = a.numerator + (a.denominator if a.kind == "BONUS" else 0)
            adjusted: deque[Lot] = deque()
            for lot in self._lots.get(i, ()):
                qty, rem = divmod(lot.qty * n, a.denominator)
                if rem:
                    raise ValueError("fractional lot entitlement unsupported")
                adjusted.append(Lot(qty, lot.cost))
            self._lots[i] = adjusted
            self._shares[i] = self.position(i) * n // a.denominator
        else:
            raise ValueError("unsupported action")
        self._actions[a.action_id] = a
        self._check()

    def _check(self) -> int:
        basis = sum(lot.cost for lots in self._lots.values() for lot in lots)
        if (
            self.available < 0
            or self.cash + self.sale_due != self.initial - self.bought + self.sold - self.fees
        ):
            raise ArithmeticError("cash reconciliation failed")
        if basis + self.disposed != self.bought or self.realised != self.sold - self.disposed:
            raise ArithmeticError("basis reconciliation failed")
        for i, qty in self._shares.items():
            if self.free_shares(i) < 0 or qty != sum(lot.qty for lot in self._lots[i]):
                raise ArithmeticError("inventory reconciliation failed")
        accounts = {
            "cash": self.cash,
            "inventory": basis,
            "capital": -self.initial,
            "sale_due": self.sale_due,
            "dividend_due": self.dividend_due,
            "dividend": -self.dividend_due,
            "fees": self.fees,
            "realised": -self.realised,
        }
        if any(self.journal.accounts.get(k, 0) != v for k, v in accounts.items()):
            raise ArithmeticError("journal reconciliation failed")
        return basis

    def snapshot(self, marks: dict[str, int]) -> Balance:
        basis = self._check()
        positions = {i: q for i, q in self._shares.items() if q}
        if any(type(marks.get(i)) is not int or marks[i] <= 0 for i in positions):
            raise ValueError("missing or invalid mark")
        market = sum(marks[i] * q for i, q in positions.items())
        equity = self.cash + self.sale_due + self.dividend_due + market
        unrealised = market - basis
        if equity - self.initial != self.realised + unrealised + self.dividend_due - self.fees:
            raise ArithmeticError("P&L reconciliation failed")
        return Balance(
            self.cash,
            self.available,
            self.sale_due,
            self.dividend_due,
            positions,
            {i: q - self._unsettled.get(i, 0) for i, q in positions.items()},
            basis,
            self.realised,
            unrealised,
            self.fees,
            equity,
        )
