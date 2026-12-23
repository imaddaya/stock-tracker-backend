"""Owner-scoped, decimal positions derived from immutable buy/sell records."""
from decimal import Decimal, localcontext
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from dependencies import get_current_user_email, require_portfolio_owner
from models import PortfolioTransaction, PortfoliosTable, UsersTable

router = APIRouter(prefix="/portfolio", tags=["positions"])


class TradeInput(BaseModel):
    side: Literal["buy", "sell"]
    quantity: Decimal = Field(gt=0, max_digits=20, decimal_places=6, allow_inf_nan=False)
    price: Decimal = Field(gt=0, max_digits=20, decimal_places=6, allow_inf_nan=False)
    request_id: UUID


def owner(db, email):
    user = db.query(UsersTable).filter_by(email=email).with_for_update().first()
    if not user:
        raise HTTPException(404, "User not found")
    return user


def position(trades):
    with localcontext() as context:
        context.prec = 60
        quantity = cost = Decimal(0)
        for trade in trades:
            if trade.side == "buy":
                quantity += trade.quantity
                cost += trade.quantity * trade.price
            else:
                cost -= cost / quantity * trade.quantity
                quantity -= trade.quantity
        return {"quantity": str(quantity), "purchase_price": str(cost / quantity if quantity else 0)}



def history(db, user_id, symbol):
    return db.query(PortfolioTransaction).filter_by(user_id=user_id, stock_symbol=symbol).order_by(PortfolioTransaction.id).all()


def trade_view(trade):
    return {"id": trade.id, "symbol": trade.stock_symbol, "side": trade.side,
            "quantity": str(trade.quantity), "price": str(trade.price), "created_at": trade.created_at}


@router.get("/positions")
def positions(db: Session = Depends(get_db), email: str = Depends(get_current_user_email)):
    user = owner(db, email)
    symbols = db.query(PortfoliosTable).filter_by(user_id=user.id).all()
    return {entry.stock_symbol: position(history(db, user.id, entry.stock_symbol)) for entry in symbols}


@router.get("/transactions/{symbol}")
def transactions(symbol: str, db: Session = Depends(get_db), email: str = Depends(get_current_user_email)):
    user = owner(db, email)
    return [trade_view(t) for t in reversed(history(db, user.id, symbol.upper()))]


@router.post("/transactions/{symbol}", status_code=201)
def record_trade(symbol: str, data: TradeInput, db: Session = Depends(get_db), email: str = Depends(require_portfolio_owner)):
    # Lock the owner first so concurrent trades/removals cannot oversell a position.
    user = owner(db, email)
    symbol = symbol.upper()
    prior = db.query(PortfolioTransaction).filter_by(user_id=user.id, request_id=str(data.request_id)).first()
    if prior:
        if (prior.stock_symbol, prior.side, prior.quantity, prior.price) != (symbol, data.side, data.quantity, data.price):
            raise HTTPException(409, "Request ID already used for a different trade")
        return trade_view(prior)
    if not db.query(PortfoliosTable).filter_by(user_id=user.id, stock_symbol=symbol).first():
        raise HTTPException(404, "Stock not found in your portfolio")
    current = position(history(db, user.id, symbol))
    if data.side == "sell" and data.quantity > Decimal(current["quantity"]):
        raise HTTPException(409, "Cannot sell more shares than you own")
    trade = PortfolioTransaction(user_id=user.id, stock_symbol=symbol, side=data.side,
                               quantity=data.quantity, price=data.price, request_id=str(data.request_id))
    db.add(trade)
    db.commit()
    db.refresh(trade)
    return trade_view(trade)
