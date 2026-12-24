from uuid import uuid4
from models import StocksTable


def test_positions_history_ownership_and_retries(client, db, make_user):
    _, headers = make_user()
    _, other = make_user("other@example.com")
    db.add(StocksTable(stock_symbol="TEST", stock_company_name="Synthetic test"))
    db.commit()
    client.post("/portfolio/add", json={"stock_symbol": "TEST"}, headers=headers)
    def trade(side, qty, price, key=None):
        return client.post("/portfolio/transactions/TEST", headers=headers,
                           json={"side": side, "quantity": qty, "price": price, "request_id": key or str(uuid4())})
    key = str(uuid4())
    assert trade("buy", "2.5", "10", key).status_code == 201
    assert trade("buy", "2.5", "10", key).status_code == 201
    assert trade("buy", "1", "10", key).status_code == 409
    assert trade("buy", "2.5", "20").status_code == 201
    assert trade("sell", "6", "30").status_code == 409
    assert trade("sell", "1", "30").status_code == 201
    pos = client.get("/portfolio/positions", headers=headers).json()["TEST"]
    assert float(pos["quantity"]) == 4 and float(pos["purchase_price"]) == 15
    assert len(client.get("/portfolio/transactions/TEST", headers=headers).json()) == 3
    assert client.get("/portfolio/positions", headers=other).json() == {}
    assert client.get("/portfolio/transactions/TEST", headers=other).json() == []
    assert client.delete("/portfolio/remove/TEST", headers=headers).status_code == 409
    assert trade("sell", "4", "30").status_code == 201
    assert client.delete("/portfolio/remove/TEST", headers=headers).status_code == 200
    assert len(client.get("/portfolio/transactions/TEST", headers=headers).json()) == 4
    assert trade("buy", "1", "10").status_code == 404


def test_trade_validation(client, db, make_user):
    _, headers = make_user()
    for qty in [0, -1, "NaN", "1.1234567"]:
        response = client.post("/portfolio/transactions/TEST", headers=headers,
                               json={"side": "buy", "quantity": qty, "price": "10", "request_id": str(uuid4())})
        assert response.status_code == 422


def test_postgres_concurrent_sales_cannot_oversell(client, db, make_user):
    from concurrent.futures import ThreadPoolExecutor
    from fastapi import HTTPException
    from sqlalchemy.orm import sessionmaker
    from routers.positions import TradeInput, record_trade
    import pytest
    if db.bind.dialect.name != "postgresql":
        pytest.skip("PostgreSQL row-lock concurrency check")
    user, headers = make_user()
    db.add(StocksTable(stock_symbol="RACE", stock_company_name="Synthetic concurrency"))
    db.commit()
    client.post("/portfolio/add", json={"stock_symbol": "RACE"}, headers=headers)
    client.post("/portfolio/transactions/RACE", headers=headers,
                json={"side": "buy", "quantity": "1", "price": "10", "request_id": str(uuid4())})
    factory = sessionmaker(bind=db.bind)
    def sell(_):
        with factory() as session:
            try:
                record_trade("RACE", TradeInput(side="sell", quantity="1", price="11", request_id=uuid4()), session, user.email)
                return 201
            except HTTPException as error:
                return error.status_code
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(sell, range(2))) == [201, 409]
    assert float(client.get("/portfolio/positions", headers=headers).json()["RACE"]["quantity"]) == 0


def test_mutations_require_the_displayed_owner_precondition(client, db, make_user):
    first, a = make_user()
    second, b = make_user("second@example.com")
    db.add_all([StocksTable(stock_symbol="SHARED", stock_company_name="Synthetic shared symbol"),
                StocksTable(stock_symbol="NEW", stock_company_name="Synthetic new symbol")])
    db.commit()
    for headers in (a, b):
        assert client.post("/portfolio/add", headers=headers, json={"stock_symbol": "SHARED"}).status_code == 201
    changed_session = {**b, "X-Portfolio-Owner-Id": str(first.id)}
    trade = {"side": "buy", "quantity": "1", "price": "10", "request_id": str(uuid4())}
    assert client.post("/portfolio/transactions/SHARED", headers=changed_session, json=trade).status_code == 409
    assert client.delete("/portfolio/remove/SHARED", headers=changed_session).status_code == 409
    assert client.post("/portfolio/add", headers=changed_session, json={"stock_symbol": "NEW"}).status_code == 409
    missing_precondition = {"Authorization": b["Authorization"]}
    assert client.post("/portfolio/transactions/SHARED", headers=missing_precondition, json=trade).status_code == 422
    assert client.post("/portfolio/add", headers=missing_precondition, json={"stock_symbol": "NEW"}).status_code == 422
    assert set(client.get("/portfolio/positions", headers=b).json()) == {"SHARED"}
    assert client.get("/portfolio/positions", headers=b).json()["SHARED"]["quantity"] == "0"
    assert second.id != first.id
